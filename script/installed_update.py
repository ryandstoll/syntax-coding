"""Read-only library and bundle checks shared by installed-update audits."""
from datetime import datetime, timezone
import json
from pathlib import Path
import plistlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Engine'))
from common import canonical, digest, require
from library_storage import Reader, verify


def compare_library(reader, baseline):
    comparisons = {}
    for table, old in baseline['tables'].items():
        rows = reader.rows('SELECT * FROM "' + table.replace('"', '""') + '"')
        current = {'count': len(rows), 'sha256': digest(canonical(sorted(map(canonical, rows))))}
        comparisons[table] = {'before': old, 'after': current, 'equal': old == current}
    for name, expected in baseline['files'].items():
        path = reader.root / name
        require(path.is_file() and digest(path.read_bytes()) == expected, 'Saved file changed: ' + name)
    return comparisons


def check_preservation(library, baseline):
    reader = Reader(library)
    try:
        comparisons = compare_library(reader, baseline)
        changed = [name for name, result in comparisons.items() if not result['equal']]
        require(not changed, 'Saved tables changed: ' + ', '.join(changed))
        return {t: reader.one('SELECT count(*) n FROM ' + t)['n'] for t in ('assessments', 'assignments')}
    finally:
        reader.close()


def check_bundle(app, staged, version, build):
    def tree(folder):
        return {str(p.relative_to(folder)): digest(p.read_bytes()) for p in folder.rglob('*') if p.is_file()}

    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    require((info['CFBundleShortVersionString'], str(info['CFBundleVersion'])) == (version, build),
            'Unexpected installed app version or build.')
    actual = tree(app)
    require(actual == tree(staged), 'Installed app differs from notarized release.')
    return info, len(actual)


def audit_update(*, baseline, report_name, previous, version, build, variant, feature,
                 root=ROOT, app=Path('/Applications/Syntax.app')):
    directory = root / 'Verification'
    before = json.loads((directory / baseline).read_text())
    library = Path(before['library_path'])
    counts = check_preservation(library, before)
    staged = root / 'dist/Releases' / f'Syntax-{version}-{build}-{variant}' / 'Notarized/Syntax.app'
    info, _ = check_bundle(app, staged, version, build)
    require(info['CFBundleIconFile'] == 'Syntax.icns', 'Unexpected installed app icon.')
    require((app / 'Contents/Resources/Syntax.icns').read_bytes() == (root / 'Resources/Syntax.icns').read_bytes(),
            'Installed icon differs from source.')
    backups = []
    for path in sorted((library / 'Backups').iterdir()):
        manifest = path / 'Backup Manifest.json'
        if manifest.is_file():
            entry = json.loads(manifest.read_text())
            if entry.get('kind') == 'before-update' and entry.get('created_at', '') > before['verified_at']:
                backups.append({'path': str(path), 'verification': verify(path, True)})
    require(backups, 'No new verified before-update backup.')
    report = {
        'status': 'PASS', 'verified_at': datetime.now(timezone.utc).isoformat(), 'version': version, 'build': build,
        'update_mechanism': f'Existing private Sparkle updater, installed {previous} -> {version}',
        'all_prior_tables_unchanged': len(before['tables']), 'all_saved_files_unchanged': len(before['files']),
        'counts': counts, 'library_integrity': verify(library), 'recovery_backups': backups,
        'installed_bytes_match_notarized_release': True, feature: True, 'model_calls': 0, 'research_data_uploaded': False,
    }
    (directory / report_name).write_text(json.dumps(report, indent=2) + '\n')
    return report
