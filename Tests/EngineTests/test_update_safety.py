"""Update preparation must preserve unfinished execution and durable research."""
import asyncio, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'Engine')]
from server import Application
from test_pipeline import Fixture
from repository import Repository
from common import canonical, uid
import planning, results, library_storage, update_safety
from execution import Runner

class UpdateSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(exist_ok=True,parents=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.base=Path(self.temp.name)
        self.f=Fixture(self.base);self.f.close()
        self.app=Application(self.base/'Workspace.syntaxlibrary',self.base/'Resources');self.f.repo=self.app.repo
    async def asyncTearDown(self):
        if self.app.update_prepared:await self.app.call('update_abort',{})
        self.app.repo.close();self.temp.cleanup()
    async def test_queued_active_paused_blocked_all_postpone_without_changing_requests(self):
        rid=self.f.run()['run_id'];r=self.app.repo
        plan=r.one('SELECT configuration_snapshot_json FROM runs WHERE id=?',(rid,))['configuration_snapshot_json'];tasks=r.rows('SELECT * FROM tasks')
        for state in ['queued','preflight','running','pausing','paused','blocked','cancelling']:
            r.db.execute('UPDATE runs SET state=? WHERE id=?',(state,rid));r.db.commit()
            self.assertFalse((await self.app.call('update_status',{}))['ready'])
            with self.assertRaisesRegex(ValueError,'Finish or explicitly cancel'):await self.app.call('update_prepare',{})
            self.assertFalse(self.app.update_prepared);self.assertEqual(r.rows('SELECT * FROM tasks'),tasks)
            self.assertEqual(r.one('SELECT configuration_snapshot_json FROM runs WHERE id=?',(rid,))['configuration_snapshot_json'],plan)
        r.db.execute("UPDATE runs SET state='cancelled'");r.db.commit();self.assertTrue((await self.app.call('update_status',{}))['ready'])
    async def test_prepared_backup_exact_database_closed_mutations_blocked_and_abort_reopens(self):
        r=self.app.repo;before=library_storage.fingerprint(r);prepared=await self.app.call('update_prepare',{})
        self.assertTrue(prepared['database_closed']);self.assertTrue(library_storage.verify(prepared['backup'],True)['ok'])
        with self.assertRaisesRegex(ValueError,'Editing resumes'):await self.app.call('save_record',{'kind':'people','fields':{'display_name':'Must not save'}})
        locked=Repository(r.root);locked.close()  # closed writer released its lock
        await self.app.call('update_abort',{});self.f.repo=self.app.repo
        self.assertEqual(library_storage.fingerprint(self.app.repo),before)
        self.assertTrue((await self.app.call('snapshot',{}))['projects'])
        self.assertFalse(self.app.update_prepared)
    async def test_failed_backup_prevents_preparation_and_keeps_writer(self):
        with patch('library_storage.backup',side_effect=OSError('Synthetic destination unavailable')):
            with self.assertRaisesRegex(OSError,'unavailable'):await self.app.call('update_prepare',{})
        self.assertFalse(self.app.update_prepared);self.assertTrue(self.app.repo.verify()['ok'])
        with self.assertRaisesRegex(ValueError,'already open'):Repository(self.app.repo.root)
    async def test_paused_run_finishes_with_same_requests_before_update_is_allowed(self):
        run=self.f.run(concurrency=2);started=asyncio.Event();r=self.app.repo
        async def transport(text,task,key):
            if task:started.set()
            await asyncio.sleep(.01)
            return {'raw':canonical(json.loads(text.split('\n',1)[1]) if key else self.f.response(task)),'session_id':uid()}
        runner=Runner(r,transport=transport);self.app.runner=runner
        runner.queue();await asyncio.wait_for(started.wait(),5);runner.action(run['run_id'],'pause');await runner.pump_task
        successes=r.rows("SELECT * FROM attempts WHERE kind='participant' AND state='valid'");requests=r.rows('SELECT complete_request_asset_id,request_sha256 FROM tasks ORDER BY id')
        self.assertFalse(update_safety.status(self.app)['ready'])
        with self.assertRaises(ValueError):update_safety.prepare(self.app)
        runner.action(run['run_id'],'resume');await runner.pump_task
        self.assertTrue(update_safety.status(self.app)['ready']);self.assertEqual(r.rows('SELECT complete_request_asset_id,request_sha256 FROM tasks ORDER BY id'),requests)
        for a in successes:self.assertEqual(r.one('SELECT count(*) n FROM attempts WHERE task_id=?',(a['task_id'],))['n'],1)
        before=library_storage.fingerprint(r);prepared=update_safety.prepare(self.app)
        update_safety.abort(self.app);self.f.repo=self.app.repo
        self.assertEqual(library_storage.fingerprint(self.app.repo),before);self.assertEqual(self.app.repo.one('SELECT count(*) n FROM assessments')['n'],4)

if __name__=='__main__':unittest.main()
