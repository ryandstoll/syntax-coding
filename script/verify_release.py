"""Verify an exported notarized Syntax app and its distributable ZIP."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import uuid
import shutil

p = argparse.ArgumentParser(); p.add_argument('--app', required=True, type=Path); p.add_argument('--date', required=True); p.add_argument('--no-global-report',action='store_true')
a = p.parse_args(); app = a.app.resolve(); root = Path(__file__).resolve().parents[1]
env = dict(os.environ, DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')

def run(args):
    result = subprocess.run(args, check=True, capture_output=True, text=True, env=env)
    return result.stdout + result.stderr

def verify(bundle):
    signature = run(['/usr/bin/codesign', '--verify', '--deep', '--strict', '--verbose=2', str(bundle)])
    details = run(['/usr/bin/codesign', '-dvvv', str(bundle)])
    if 'TeamIdentifier=3CCKFLGVCW' not in details or 'flags=0x10000(runtime)' not in details:
        raise ValueError('Unexpected signing team or hardened runtime.')
    ticket = run(['/usr/bin/xcrun', 'stapler', 'validate', str(bundle)])
    gatekeeper = run(['/usr/sbin/spctl', '--assess', '--type', 'execute', '--verbose=2', str(bundle)])
    if 'source=Notarized Developer ID' not in gatekeeper:
        raise ValueError('Gatekeeper did not confirm notarized Developer ID distribution.')
    return {'signature': signature.strip(), 'notarization_ticket': ticket.strip(), 'gatekeeper': gatekeeper.strip(), 'details': details.strip()}

info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
assert info['CFBundleIdentifier'] == 'io.pathways.syntax'
assert info['CFBundleName'] == 'Syntax'
assert info.get('SyntaxDistribution') is True and 'SyntaxDevelopmentRoot' not in info
for path in app.rglob('*'):
    if path.is_symlink() and app not in path.resolve().parents: raise ValueError('External bundle link.')
    framework_versions = path.name == 'Versions' and path.parent.suffix == '.framework'
    if path.suffix == '.syntaxlibrary': raise ValueError('Research library found in app bundle.')
    if path.name in {'Setup Progress.json', 'Model Downloads.json', 'Preferences.json', 'AI Settings.json', 'Workspace.sqlite', 'Research.sqlite', 'auth.json', 'Library.json', 'Storage State.json', 'Cloud Connection.json', 'Cloud Change Token', 'Coding Inputs.jsonl', 'Drafts', 'Originals', 'Versions'} and not framework_versions:
        raise ValueError('Research or account state found inside app bundle.')
checks = verify(app)
name = f"Syntax-{info['CFBundleShortVersionString']}-{info['CFBundleVersion']}-{a.date}"
archive = app.parent / (name + '.zip')
if archive.exists(): raise ValueError('Release ZIP already exists; choose a fresh release folder.')
run(['/usr/bin/ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(app), str(archive)])
extracted = root / 'Verification' / ('Release Extracted-' + uuid.uuid4().hex[:8]); extracted.mkdir()
run(['/usr/bin/ditto', '-x', '-k', str(archive), str(extracted)])
extracted_app = extracted / app.name
extracted_checks = verify(extracted_app)
files = lambda folder: {str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.rglob('*') if path.is_file()}
assert files(app) == files(extracted_app)
report = {'verified_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'PASS', 'app_version': info['CFBundleShortVersionString'],
          'build': info['CFBundleVersion'], 'app': str(app), 'zip': str(archive), 'zip_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
          'checks': checks, 'extracted_checks': extracted_checks, 'extracted_files_exact_match': True,
          'architecture': 'Apple Silicon', 'minimum_macos': info['LSMinimumSystemVersion'], 'research_files_in_release': 0}
(app.parent / 'Release Verification.json').write_text(json.dumps(report, indent=2) + '\n')
if not a.no_global_report:(root / 'Verification/Release Verification.json').write_text(json.dumps(report, indent=2) + '\n')
shutil.rmtree(extracted)
print(archive)
