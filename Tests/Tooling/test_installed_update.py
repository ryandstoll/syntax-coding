"""Installed-update checks against a synthetic app, library and verified backup."""
import json
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'script'))
from installed_update import audit_update
from common import canonical, digest
from library_storage import backup
from repository import Repository


class InstalledUpdateTests(unittest.TestCase):
    def test_audit_preserves_scope_and_rejects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / 'Installed.app'
            (app / 'Contents/Resources').mkdir(parents=True)
            (root / 'Resources').mkdir()
            (root / 'Verification').mkdir()
            info = {'CFBundleShortVersionString': '1.0', 'CFBundleVersion': 2, 'CFBundleIconFile': 'Syntax.icns'}
            (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
            for folder in (root, app / 'Contents'):
                (folder / 'Resources/Syntax.icns').write_bytes(b'fixture')
            shutil.copytree(app, root / 'dist/Releases/Syntax-1.0-2-Test/Notarized/Syntax.app')
            repo = Repository(root / 'Fixture.syntaxlibrary')
            try:
                rows = repo.rows('SELECT * FROM library')
                before = {'library_path': str(repo.root), 'verified_at': '2000-01-01',
                          'tables': {'library': {'count': len(rows), 'sha256': digest(canonical(sorted(map(canonical, rows))))}},
                          'files': {'Library.json': digest((repo.root / 'Library.json').read_bytes())}}
                backup(repo, kind='before-update')
            finally:
                repo.close()
            baseline = root / 'Verification/Before.json'
            baseline.write_text(json.dumps(before))
            args = dict(root=root, app=app, baseline=baseline.name, report_name='After.json',
                        previous='0.9', version='1.0', build='2', variant='Test', feature='fixture_installed')
            report = audit_update(**args)
            self.assertTrue(report['fixture_installed'])
            self.assertEqual(len(report['recovery_backups']), 1)
            self.assertEqual(json.loads((root / 'Verification/After.json').read_text()), report)
            (app / 'extra').write_text('unexpected')
            with self.assertRaisesRegex(ValueError, 'differs from notarized'):
                audit_update(**args)
            before['tables']['library']['count'] = 0
            baseline.write_text(json.dumps(before))
            with self.assertRaisesRegex(ValueError, 'tables changed'):
                audit_update(**args)
