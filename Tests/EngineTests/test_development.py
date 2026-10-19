"""Development isolation and deterministic end-to-end coding, no account/model access."""
import asyncio,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Engine'))
import development
from server import Application
from account import environment,isolation_args
from common import uid

class DevelopmentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve()
        self.env=patch.dict(os.environ,{'SYNTAX_APP_ENVIRONMENT':'test','SYNTAX_WORKSPACE_ROOT':str(self.root),'SYNTAX_SIMULATED_CODING':'1'});self.env.start()
        self.app=Application(self.root/'Fictional.syntaxlibrary',self.root,seed_starter=False)
    async def asyncTearDown(self):
        self.app.repo.close();self.env.stop();self.temp.cleanup()
    async def test_seed_runs_multiple_people_sessions_and_dimensions_without_account(self):
        r=self.app.repo
        with patch('execution.executable',side_effect=AssertionError('No CLI in simulation')):
            development.seed(r);development.seed(r)
            self.assertEqual(r.one('SELECT count(*) n FROM transcripts')['n'],4)
            self.assertEqual(r.one('SELECT count(*) n FROM dimensions')['n'],2)
            self.app.runner.queue();await self.app.runner.pump_task
        self.assertEqual(r.one("SELECT count(*) n FROM tasks WHERE status!='Valid'")['n'],0)
        self.assertGreater(r.one('SELECT count(*) n FROM assignments')['n'],0)
        plans=[json.loads(x['configuration_snapshot_json']) for x in r.rows('SELECT * FROM runs')]
        self.assertTrue(all('synthetic' in p['transport'] for p in plans))
        self.assertTrue(all(a['input_tokens'] is None and a['output_tokens'] is None for a in r.rows('SELECT * FROM attempts')))
        result=await self.app.call('account',{'action':'login'});self.assertEqual(result['type'],'simulation')
        await self.app.call('export',{'destination':str(self.root/'Export')})
        manifest=json.loads((self.root/'Export/Export Manifest.json').read_text())
        self.assertEqual(manifest['environment'],{'kind':'test','simulated':True})
    async def test_request_and_validation_failures_stay_distinct(self):
        import planning
        r=self.app.repo;development.seed(r)
        r.db.execute("UPDATE runs SET state='cancelled'");r.db.commit()
        base=json.loads(r.one('SELECT configuration_snapshot_json FROM runs')['configuration_snapshot_json'])
        rt=r.one('SELECT * FROM run_targets')
        cfg=r.one('SELECT * FROM configurations WHERE id=?',(rt['configuration_id'],))
        req={'project_id':r.one('SELECT id FROM projects')['id'],'preparation_ids':[rt['preparation_id']],'prompt_ids':[cfg['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':8}
        for scenario,expected in [('invalid_response','Validation Failed'),('request_failure','Request Failed')]:
            await self.app.call('development_scenario',{'scenario':scenario})
            run=planning.freeze(r,req|{'name':scenario});self.app.runner.queue();await self.app.runner.pump_task
            states=[t['status'] for t in r.rows('SELECT t.* FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=?',(run['run_id'],))]
            self.assertIn(expected,states)
    async def test_guards_block_external_libraries_cloud_and_aliases(self):
        with tempfile.TemporaryDirectory() as other:
            external=Path(other)/'External.syntaxlibrary';external.mkdir()
            with patch.dict(os.environ,{'SYNTAX_PROTECTED_LIBRARIES':json.dumps([str(external)])}):
                with self.assertRaises(ValueError):development.safe_path(external)
            for method,p in [('library_open',{'path':str(external)}),('library_create',{'path':str(external/'New')}),('sync_enable',{})]:
                with self.assertRaises(ValueError):await self.app.call(method,p)
            link=self.root/'Alias';link.symlink_to(external,target_is_directory=True)
            with self.assertRaises(ValueError):development.safe_path(link,managed=True)
        with self.assertRaises(ValueError):development.safe_path(Path.home()/'Library/Application Support/Syntax/Libraries')
    async def test_account_namespace_ignores_ambient_auth(self):
        with patch.dict(os.environ,{'CODEX_HOME':'/tmp/unrelated','CODEX_ACCESS_TOKEN':'fictional','OPENAI_API_KEY':'fictional'}):
            env=environment();self.assertEqual(env['CODEX_HOME'],str(self.root/'Codex'))
            self.assertNotIn('CODEX_ACCESS_TOKEN',env);self.assertNotIn('OPENAI_API_KEY',env)
        self.assertIn('cli_auth_credentials_store="file"',isolation_args())
        with tempfile.TemporaryDirectory() as other:
            (self.root/'Codex').rmdir()
            (self.root/'Codex').symlink_to(other,target_is_directory=True)
            with self.assertRaises(ValueError):environment()
