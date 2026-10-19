"""Dimension identity, immutable versions and recoverable deletion regressions."""
import asyncio,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
from server import Application
import codebooks

class CodebookTests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/'Verification'/'Test Work';parent.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=parent)
        self.app=Application(Path(self.temp.name)/'Library.syntaxlibrary',Path(self.temp.name)/'Resources')
        self.repo=self.app.repo
        self.request={'dimension_key':'SYN','name':'Synthetic dimension','codebook_version':'1.0','prompt_version':'1.0-P1','master_prompt':'Master prompt version: 1.0-P1\nDimension ID: SYN\nCodebook version: 1.0\nContext policy: preceding=1; following=0\n\ncode must be one of:\n- EXAMPLE\n\nEXAMPLE: synthetic fixture.\n','codes':[{'key':'EXAMPLE','label':'Example','definition':'Synthetic fixture.'}],'editor_mode':'new'}
        self.saved=codebooks.save(self.repo,self.request)
    def tearDown(self):self.repo.close();self.temp.cleanup()
    def version_request(self):
        return self.request|{'editor_mode':'version','dimension_id':self.saved['dimension_id'],'codebook_version':'1.1','prompt_version':'1.1-P1','master_prompt':self.request['master_prompt'].replace('1.0','1.1')}
    def test_new_version_stays_under_parent_and_refreshes_catalog(self):
        old=codebooks.detail(self.repo,self.saved['dimension_id'])
        saved=asyncio.run(self.app.call('codebook_save',self.version_request()))
        self.assertEqual(saved['dimension_id'],self.saved['dimension_id'])
        snapshot=self.app.snapshot();self.assertEqual(len(snapshot['dimensions']),1)
        self.assertEqual(snapshot['dimensions'][0]['version_count'],2)
        detail=codebooks.detail(self.repo,saved['dimension_id']);self.assertEqual(len(detail['versions']),2)
        self.assertEqual(next(v for v in detail['versions'] if v['id']==old['versions'][0]['id']),old['versions'][0])
        self.assertIn(saved['prompt_version_id'],[v['id'] for v in detail['versions']])
    def test_new_version_cannot_change_dimension_identity(self):
        req=self.version_request()
        with self.assertRaisesRegex(ValueError,'parent dimension identity'):
            codebooks.save(self.repo,req|{'dimension_key':'OTHER','master_prompt':req['master_prompt'].replace('Dimension ID: SYN','Dimension ID: OTHER')})
        with self.assertRaisesRegex(ValueError,'parent dimension identity'):codebooks.save(self.repo,req|{'name':'Different name'})
        with self.assertRaisesRegex(ValueError,'parent dimension'):codebooks.save(self.repo,req|{'dimension_id':None})
        self.assertEqual(len(self.app.snapshot()['dimensions']),1)
    def test_new_and_duplicate_require_unique_identity(self):
        for mode in ['new','duplicate']:
            with self.assertRaisesRegex(ValueError,'already exists'):codebooks.save(self.repo,self.request|{'editor_mode':mode})
        copy=codebooks.save(self.repo,self.request|{'editor_mode':'duplicate','dimension_key':'SYN-copy','name':'Synthetic copy','master_prompt':self.request['master_prompt'].replace('Dimension ID: SYN','Dimension ID: SYN-copy')})
        self.assertNotEqual(copy['dimension_id'],self.saved['dimension_id'])
        self.assertEqual(len(self.app.snapshot()['dimensions']),2)
    def test_delete_restore_preserves_versions_and_hides_new_run_choices(self):
        original=codebooks.detail(self.repo,self.saved['dimension_id'])
        asyncio.run(self.app.call('codebook_delete',{'id':self.saved['dimension_id']}))
        snapshot=self.app.snapshot();self.assertEqual(snapshot['dimensions'],[]);self.assertEqual(snapshot['prompts'],[])
        self.assertEqual(snapshot['deleted_dimensions'][0]['id'],self.saved['dimension_id'])
        self.assertEqual(codebooks.detail(self.repo,self.saved['dimension_id'])['versions'],original['versions'])
        with self.assertRaisesRegex(ValueError,'Restore'):codebooks.save(self.repo,self.version_request())
        asyncio.run(self.app.call('codebook_restore',{'id':self.saved['dimension_id']}))
        self.assertEqual(self.app.snapshot()['deleted_dimensions'],[])
        self.assertEqual(len(self.app.snapshot()['prompts']),1)
        self.assertEqual(codebooks.detail(self.repo,self.saved['dimension_id']),original)
    def test_prompt_only_version_is_counted_in_studio(self):
        saved=codebooks.save(self.repo,self.version_request()|{'codebook_version':'1.0','master_prompt':self.version_request()['master_prompt'].replace('Codebook version: 1.1','Codebook version: 1.0')})
        self.assertEqual(saved['codebook_version_id'],self.saved['codebook_version_id'])
        self.assertEqual(self.app.snapshot()['dimensions'][0]['version_count'],2)

if __name__=='__main__':unittest.main()
