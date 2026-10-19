import importlib.util,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('reset_development',ROOT/'script/reset_development.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class ResetTests(unittest.TestCase):
 def test_only_fictional_library_removed_credentials_retained(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)/'Development';root.mkdir();prod=Path(temp)/'Production';prod.mkdir();(prod/'keep').write_text('untouched')
   (root/'Development Root.json').write_text(json.dumps({'format':1,'purpose':'syntax-development-root'}))
   (root/'Codex').mkdir();(root/'Codex/keep').write_text('fictional credential sentinel')
   lib=root/'Libraries/Test.syntaxlibrary';lib.mkdir(parents=True);(lib/'Development Workspace.json').write_text(json.dumps({'format':1,'purpose':'syntax-fictional-development'}))
   module.reset(root,prod);self.assertFalse(lib.exists());self.assertTrue((root/'Codex/keep').exists());self.assertEqual((prod/'keep').read_text(),'untouched')
 def test_unknown_unmarked_and_alias_paths_are_preserved(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)/'Development';root.mkdir();prod=Path(temp)/'Production';prod.mkdir()
   with self.assertRaises(OSError):module.reset(root,prod)
   (root/'Development Root.json').write_text(json.dumps({'format':1,'purpose':'syntax-development-root'}))
   (root/'Keep.txt').write_text('keep')
   with self.assertRaises(ValueError):module.reset(root,prod)
   alias=Path(temp)/'Alias';alias.symlink_to(prod,target_is_directory=True)
   with self.assertRaises(ValueError):module.reset(alias,prod)
   with self.assertRaises(ValueError):module.reset(Path(temp),prod)
