#!/usr/bin/env python3
"""Audit commit candidates or staged blobs without displaying credential values."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BLOCKED_ROOTS = {'.build', 'Runtime', 'dist', 'Development Library', 'Verification',
                 'Private Update Access', 'Imports', 'Exports'}
BLOCKED_PARTS = {'node_modules', '__pycache__', '.venv', 'xcuserdata', 'DerivedData'}
BLOCKED_FILES = {'auth.json', '.DS_Store', 'Research.sqlite', 'Library.json', 'Storage State.json',
                 'Coding Inputs.jsonl', 'Prepared Transcript.xlsx', 'Cloud Connection.json'}
BLOCKED_CONFIG = {'Signing/Distribution.json', 'UpdateService/deployment.json'}
RULES = {
    'private signing key': rb'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----',
    'GitHub credential': rb'\b(?:gh[pousr]_[A-Za-z0-9_]{30,}|github_pat_[A-Za-z0-9_]{50,})\b',
    'OpenAI credential': rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}\b',
    'Syntax activation credential': rb'\bsnt_[0-9a-f]{32}_[A-Za-z0-9_-]{40,}\b',
    'AWS access credential': rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'literal bearer credential': rb'Bearer [A-Za-z0-9_-]{32,}',
    'machine-specific home path': rb'/Users' + rb'/(?!example/|yourname/)[^/\s]+/',
}
IGNORE_PROBES = ['Verification/private-response.json', 'Development Library/Test.syntaxlibrary/Research.sqlite',
                 'Runtime/bin/python3.12', 'dist/Syntax.app/Contents/MacOS/Syntax', '.build/RepositoryProbe/Syntax',
                 'Private Update Access/test.activation-code.txt', 'Signing/Cloud Production.private.json',
                 'Signing/Profiles/test.provisionprofile', 'Signing/Distribution.json', 'UpdateService/deployment.json',
                 '.env', 'Imports/Source.verbatim/Project.json', 'Exports/People.csv']


def git(*args, input=None):
    return subprocess.run(['git', '-C', str(ROOT), *args], input=input,
                          check=True, capture_output=True).stdout


def blocked(path):
    p = PurePosixPath(path)
    return (p.parts[0] in BLOCKED_ROOTS or bool(set(p.parts) & BLOCKED_PARTS)
            or p.name in BLOCKED_FILES or path in BLOCKED_CONFIG
            or p.name.startswith('.env') and p.name != '.env.example'
            or path.startswith('Signing/Profiles/')
            or path.startswith('Signing/Provisioning/DeveloperID/')
            or path.startswith('Documentation/README History')
            or any(x.endswith(('.app', '.xcarchive', '.syntaxlibrary', '.verbatim')) for x in p.parts)
            or p.name.endswith(('.private.json', '.activation-code.txt', '.provisionprofile', '.mobileprovision',
                                '.p12', '.pfx', '.pem', '.key', '.sqlite', '.sqlite-wal', '.sqlite-shm',
                                '.sqlite3', '.dmg', '.zip', '.pyc')))


def audit(staged=False):
    if Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve() != ROOT:
        raise ValueError('Run this audit against Syntax’s own Git repository.')
    probes = ('\n'.join(IGNORE_PROBES) + '\n').encode()
    ignored = git('check-ignore', '--no-index', '--stdin', input=probes).decode().splitlines()
    failures = [{'path': p, 'reason': 'Required exclusion is missing'} for p in IGNORE_PROBES if p not in ignored]
    if staged:
        entries = []
        for entry in git('ls-files', '--stage', '-z').split(b'\0'):
            if not entry:
                continue
            metadata, name = entry.split(b'\t', 1)
            mode, oid, stage = metadata.decode().split()
            if stage != '0':
                raise ValueError('Resolve index conflicts before checking the repository.')
            entries.append((name.decode(), mode, oid))
    else:
        names = sorted(set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').decode().split('\0')) - {''})
        entries = [(p, '120000' if (ROOT / p).is_symlink() else '', None) for p in names]
    # Match any existing local activation values without logging or copying them.
    known_private_values = []
    local_access = ROOT / 'Private Update Access'
    if local_access.is_dir():
        known_private_values = [p.read_bytes().strip() for p in local_access.rglob('*.activation-code.txt')]
        known_private_values = [value for value in known_private_values if len(value) >= 20]
    total = 0
    hashes = {}
    for path, mode, oid in entries:
        if blocked(path):
            failures.append({'path': path, 'reason': 'Local data, credentials or generated artifact must not be committed'})
            continue
        if mode in {'120000', '160000'}:
            failures.append({'path': path, 'reason': 'Review symbolic links or embedded repositories explicitly'})
            continue
        if oid:
            data = git('cat-file', 'blob', oid)
        else:
            data = (ROOT / path).read_bytes()
        total += len(data)
        hashes[path] = hashlib.sha256(data).hexdigest()
        if len(data) > 10 * 1024 * 1024:
            failures.append({'path': path, 'reason': 'File exceeds the 10 MiB source repository limit'})
        if any(value in data for value in known_private_values):
            failures.append({'path': path, 'reason': 'Existing local activation credential'})
        for label, pattern in RULES.items():
            match = re.search(pattern, data)
            if match:
                failures.append({'path': path, 'line': data[:match.start()].count(b'\n') + 1, 'reason': label})
    return {'status': 'FAIL' if failures else 'PASS', 'scope': 'staged blobs' if staged else 'commit candidates',
            'file_count': len(entries), 'total_bytes': total, 'ignore_probes': len(IGNORE_PROBES),
            'file_sha256': hashes, 'findings': failures, 'known_private_values_checked': len(known_private_values),
            'limits': 'Checks known credential patterns and excluded paths; review newly added data manually.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--staged', action='store_true')
    p.add_argument('--report', type=Path, help='Optional local report, normally under ignored Verification/.')
    args = p.parse_args()
    report = audit(args.staged)
    if args.report:
        target = args.report.resolve()
        if not target.is_relative_to(ROOT / 'Verification'):
            p.error('Save reports inside the ignored Verification directory.')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2) + '\n')
    summary = {k: v for k, v in report.items() if k != 'file_sha256'}
    print(json.dumps(summary, indent=2))
    return 1 if report['findings'] else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
