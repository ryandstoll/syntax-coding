"""Repository guards use disposable Git indexes and fictional credentials only."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RepositoryGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='syntax-repository-guard-')
        self.root = Path(self.temp.name)
        (self.root / 'script').mkdir()
        for name in ['.gitignore', '.gitattributes', 'script/check_repository.py']:
            shutil.copy2(ROOT / name, self.root / name)
        self.git('init', '-q')
        self.git('add', '.gitignore', '.gitattributes', 'script/check_repository.py')

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True).stdout

    def audit(self):
        result = subprocess.run([sys.executable, str(self.root / 'script/check_repository.py'), '--staged'],
                                cwd=self.root, capture_output=True, text=True)
        return result.returncode, json.loads(result.stdout)

    def test_clean_source_is_accepted(self):
        code, report = self.audit()
        self.assertEqual(code, 0)
        self.assertEqual(report['findings'], [])

    def test_forced_research_file_is_rejected(self):
        file = self.root / 'Verification/research.json'
        file.parent.mkdir()
        file.write_text('{"fictional":true}')
        self.git('add', '--force', 'Verification/research.json')
        code, report = self.audit()
        self.assertEqual(code, 1)
        self.assertTrue(any(r['path'] == 'Verification/research.json' for r in report['findings']))

    def test_staged_secret_is_rejected_after_working_copy_is_cleaned(self):
        file = self.root / 'example.txt'
        file.write_text('-----BEGIN ' + 'PRIVATE KEY-----\nFICTIONAL TEST DATA\n')
        self.git('add', 'example.txt')
        file.write_text('The working copy has no credential.')
        code, report = self.audit()
        self.assertEqual(code, 1)
        self.assertTrue(any(r['reason'] == 'private signing key' for r in report['findings']))

    def test_fictional_activation_credential_is_rejected(self):
        file = self.root / 'example.txt'
        file.write_text('snt_' + '0' * 32 + '_' + 'x' * 43)
        self.git('add', 'example.txt')
        code, report = self.audit()
        self.assertEqual(code, 1)
        self.assertTrue(any(r['reason'] == 'Syntax activation credential' for r in report['findings']))

    def test_symbolic_link_is_rejected(self):
        (self.root / 'example.txt').symlink_to('missing-target.txt')
        self.git('add', 'example.txt')
        code, report = self.audit()
        self.assertEqual(code, 1)
        self.assertTrue(any('symbolic links' in r['reason'] for r in report['findings']))

    def test_prompt_and_fixture_bytes_are_preserved_in_git(self):
        data = b'Exact bytes, including trailing spaces.  \r\nSecond line.\r\n'
        for name in ['Resources/LOC-0.3 Master Prompt.txt', 'Tests/Fixtures/example.txt']:
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            self.git('add', name)
            self.assertEqual(self.git('show', ':' + name), data)


if __name__ == '__main__':
    unittest.main()
