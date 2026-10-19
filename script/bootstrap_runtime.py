#!/usr/bin/env python3
"""Restore the ignored, pinned runtime from a verified signed Syntax app. No downloads."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'Resources/Runtime Manifest.json'


def validate(runtime, expected):
    runtime = runtime.resolve()
    executable = runtime / 'bin/python3.12'
    if not executable.is_file():
        raise ValueError('The runtime has no bin/python3.12.')
    forbidden = {'auth.json', 'Research.sqlite', 'Library.json', 'Cloud Connection.json'}
    for path in runtime.rglob('*'):
        if path.name in forbidden or path.suffix == '.syntaxlibrary':
            raise ValueError('Research or credential state is not a runtime dependency.')
        if path.is_symlink() and not path.resolve().is_relative_to(runtime):
            raise ValueError('The runtime contains a link outside its own folder.')
    env = dict(os.environ, PYTHONHOME=str(runtime), PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
    env.pop('PYTHONPATH', None)
    probe = """import sys,json,importlib.metadata,spacy,openpyxl,sqlite3
normalize=lambda name:name.lower().replace('_','-').replace('.','-')
print(json.dumps({'python':sys.version.split()[0], 'packages':{normalize(d.metadata['Name']):d.version for d in importlib.metadata.distributions()}}))"""
    result = subprocess.run([str(executable), '-s', '-B', '-c', probe], env=env,
                            cwd=runtime, check=True, capture_output=True, text=True)
    actual = json.loads(result.stdout)
    normalize = lambda name: name.lower().replace('_', '-').replace('.', '-')
    packages = {normalize(k): v for k, v in expected['packages'].items()}
    if actual['python'] != expected['python'].split()[0] or actual['packages'] != packages:
        raise ValueError('The runtime differs from Resources/Runtime Manifest.json; no substitution is allowed.')
    return {'python': actual['python'], 'pinned_packages': len(packages), 'status': 'PASS'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-app', type=Path, help='A signed Syntax.app from the team’s release channel.')
    parser.add_argument('--check', action='store_true', help='Verify the existing local Runtime without changing it.')
    args = parser.parse_args()
    expected = json.loads(MANIFEST.read_text())
    destination = ROOT / 'Runtime'
    if args.check:
        if args.from_app:
            parser.error('Choose --check or --from-app.')
        print(json.dumps(validate(destination, expected)))
        return
    if args.from_app is None:
        parser.error('Provide --from-app /Applications/Syntax.app, or use --check.')
    if destination.exists():
        raise ValueError('Runtime already exists. Use --check; existing runtimes are never overwritten.')
    if sys.platform != 'darwin':
        raise ValueError('The packaged runtime requires macOS.')
    app = args.from_app.expanduser().resolve()
    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    if info.get('CFBundleIdentifier') != 'io.pathways.syntax' or info.get('SyntaxDistribution') is not True:
        raise ValueError('Choose the signed production Syntax application.')
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(app)], check=True,
                   capture_output=True, text=True)
    details = subprocess.run(['/usr/bin/codesign', '-dvvv', str(app)], check=True,
                             capture_output=True, text=True).stderr
    team = json.loads((ROOT / 'Signing/Cloud Configuration.example.json').read_text())['team_id']
    if f'TeamIdentifier={team}' not in details or 'Authority=Developer ID Application:' not in details:
        raise ValueError('The application is not signed by Syntax’s developer team.')
    resources = app / 'Contents/Resources'
    if json.loads((resources / 'Runtime Manifest.json').read_text()) != expected:
        raise ValueError('This release has a different runtime manifest. Choose a matching Syntax release.')
    source = resources / 'Runtime'
    validate(source, expected)
    stage = Path(tempfile.mkdtemp(prefix='.runtime-bootstrap-', dir=ROOT))
    try:
        shutil.copytree(source, stage / 'Runtime', symlinks=True)
        report = validate(stage / 'Runtime', expected)
        (stage / 'Runtime').rename(destination)
    finally:
        shutil.rmtree(stage)
    output = ROOT / 'Verification/Runtime Bootstrap Verification.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report | {'source_version': info['CFBundleShortVersionString'],
                                         'source_build': info['CFBundleVersion'],
                                         'source_signature_verified': True}, indent=2) + '\n')
    print(json.dumps(report | {'runtime_restored': True}))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
