"""Storage fault, recovery and scheduling tests. No live model/API calls."""
import asyncio, json, sqlite3, sys, tempfile, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
import library_storage as storage, results, research
from repository import Repository
from common import canonical, digest, atomic
from server import Application
from test_pipeline import Fixture

class StorageTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.base=Path(self.temp.name);self.f=Fixture(self.base);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def completed(self):
        rid=self.f.run(manual=True)['run_id']
        for t in self.r.rows('SELECT * FROM tasks ORDER BY input_order'):results.accept(self.r,t['id'],self.f.response(t),origin='manual',author='Synthetic tester')
        self.r.db.execute("UPDATE runs SET state='completed' WHERE id=?",(rid,));self.r.db.commit();return rid
    def test_wal_backup_restore_retains_ids_evidence_and_all_run_files(self):
        self.completed();extra=self.r.root/'Runs/audit/nested/Exact.txt';atomic(extra,b'unchanged\r\n\xf0\x9f\xa7\xad')
        before=storage.fingerprint(self.r);backup=self.r.backup();self.assertTrue(storage.verify(backup['path'],True)['ok'])
        restored=storage.restore(backup['path'],self.base/'Restored.syntaxlibrary')
        recovered=Repository(restored['path'])
        try:
            self.assertEqual(storage.fingerprint(recovered),before)
            self.assertEqual(results.descriptives(recovered,{'run_id':self.r.one('SELECT id FROM runs')['id']})['assignment_count'],4)
            self.assertEqual((recovered.root/'Runs/audit/nested/Exact.txt').read_bytes(),extra.read_bytes())
        finally:recovered.close()
        self.assertTrue(self.r.root.exists());self.assertTrue(Path(backup['path']).exists())
    def test_move_preserves_source_and_exact_logical_content(self):
        self.completed();before=storage.fingerprint(self.r);m=storage.relocate(self.r,self.base/'Moved.syntaxlibrary');other=Repository(m['path'])
        try:self.assertEqual(storage.fingerprint(other),before)
        finally:other.close()
        self.assertTrue(self.r.root.exists());self.assertTrue(storage.verify(self.r.root)['ok'])
    def test_failed_copy_never_installs_or_overwrites_source(self):
        before=storage.fingerprint(self.r);target=self.base/'Failure.syntaxlibrary'
        with patch('library_storage.shutil.copyfile',side_effect=OSError('synthetic disk full')):
            with self.assertRaisesRegex(OSError,'disk full'):storage.relocate(self.r,target)
        self.assertFalse(target.exists());self.assertEqual(storage.fingerprint(self.r),before)
        self.assertTrue(list(self.base.glob('.Failure*.incomplete-*')))
        ledger=[json.loads(p.read_text()) for p in self.base.glob('.Syntax-transfer-*.json')];self.assertEqual(ledger[0]['state'],'failed')
    def test_existing_destination_never_overwritten(self):
        destination=self.base/'Existing';destination.mkdir();atomic(destination/'Keep.txt','keep')
        with self.assertRaisesRegex(ValueError,'existing library'):self.r.backup(destination)
        self.assertEqual((destination/'Keep.txt').read_text(),'keep')
    def test_restore_rejects_changed_missing_and_extra_files(self):
        for fault in ['changed','missing','extra']:
            backup=self.r.backup();folder=Path(backup['path']);asset=next(p for p in (folder/'Assets').rglob('*') if p.is_file())
            if fault=='changed':asset.write_text('changed')
            elif fault=='missing':asset.unlink()
            else:atomic(folder/'Unexpected.txt','unexpected')
            target=self.base/(fault+'.syntaxlibrary')
            with self.assertRaises((ValueError,FileNotFoundError)):storage.restore(folder,target)
            self.assertFalse(target.exists())
    def test_symlink_asset_rejected(self):
        asset=next(p for p in (self.r.root/'Assets').rglob('*') if p.is_file());outside=self.base/'Outside';outside.write_bytes(asset.read_bytes());asset.unlink();asset.symlink_to(outside)
        with self.assertRaisesRegex(ValueError,'symbolic'):self.r.backup()
    def test_automatic_due_changed_enabled_and_external_destination(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc);first=storage.automatic(self.r,start);self.assertIn('path',first)
        self.assertEqual(storage.automatic(self.r,start+timedelta(hours=23))['skipped'],'not due')
        self.assertEqual(storage.automatic(self.r,start+timedelta(days=1))['skipped'],'unchanged')
        self.r.set_setting('default_concurrency',16)
        self.assertIn('path',storage.automatic(self.r,start+timedelta(days=1)))
        storage.configure(self.r,{'automatic_enabled':False});self.assertEqual(storage.automatic(self.r,start+timedelta(days=3))['skipped'],'disabled')
        external=self.base/'Other disk';external.mkdir();storage.configure(self.r,{'automatic_enabled':True,'backup_destination':str(external)})
        self.r.set_setting('default_concurrency',32);third=storage.automatic(self.r,start+timedelta(days=3));self.assertTrue(Path(third['path']).is_relative_to(external));self.assertEqual(len(storage.history(self.r)),3)
    def test_unavailable_destination_surfaces_failure_and_keeps_prior_snapshot(self):
        good=self.r.backup();external=self.base/'Disk';external.mkdir();storage.configure(self.r,{'backup_destination':str(external)});external.rmdir()
        result=storage.automatic(self.r);self.assertIn('error',result);self.assertIn('unavailable',storage.status(self.r)['last_error']);self.assertTrue(Path(good['path']).exists());self.assertFalse(external.exists())
    def test_retention_preserves_manual_and_migration_and_weekly(self):
        manual=self.r.backup();migration=storage.backup(self.r,kind='migration');base=datetime(2026,1,1,tzinfo=timezone.utc)
        for i in range(45):
            self.r.set_setting('synthetic_revision',i);storage.backup(self.r,kind='automatic',stamp=(base+timedelta(days=i)).isoformat().replace('+00:00','Z'))
        history=storage.history(self.r);auto=[x for x in history if x['kind']=='automatic']
        self.assertEqual(len(auto),11);self.assertEqual({x['kind'] for x in history},{'automatic','manual','migration'})
        self.assertTrue(Path(manual['path']).exists());self.assertTrue(Path(migration['path']).exists())
    def test_queued_active_interrupted_and_unfinished_moves_block(self):
        rid=self.f.run()['run_id']
        for state in ['queued','running','preflight','pausing','cancelling']:
            self.r.db.execute('UPDATE runs SET state=? WHERE id=?',(state,rid));self.r.db.commit()
            with self.assertRaisesRegex(ValueError,'Pause queued'):self.r.backup()
        self.r.db.execute("UPDATE runs SET state='paused'");self.r.db.commit()
        self.assertTrue(self.r.backup())
        with self.assertRaisesRegex(ValueError,'frozen working-directory'):storage.relocate(self.r,self.base/'Move')
    def test_newer_schema_rejected_without_mutation(self):
        self.r.db.execute('UPDATE library SET schema_version=99');self.r.db.commit();before=storage.fingerprint(self.r)
        with self.assertRaisesRegex(ValueError,'different Syntax'):storage.verify(self.r.root)
        self.assertEqual(storage.fingerprint(self.r),before)
    def test_restore_cannot_overwrite_live_library(self):
        backup=self.r.backup();before=storage.fingerprint(self.r)
        with self.assertRaisesRegex(ValueError,'new directory'):storage.restore(backup['path'],self.r.root)
        self.assertEqual(storage.fingerprint(self.r),before)
    def test_tampered_backup_manifest_cannot_escape_folder(self):
        backup=self.r.backup();p=Path(backup['path'])/'Backup Manifest.json';m=json.loads(p.read_text());m['files']['../Secret.txt']='0'*64;p.write_text(canonical(m))
        with self.assertRaisesRegex(ValueError,'Unsafe relative'):storage.verify(backup['path'],True)

class LibraryServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.base=Path(self.temp.name);self.app=Application(self.base/'First.syntaxlibrary',self.base/'Resources')
    async def asyncTearDown(self):self.app.repo.close();self.temp.cleanup()
    async def test_valid_model_original_and_manual_revision_survive_restore(self):
        from execution import Runner
        from common import uid
        # Build a fixture owned by a separate repository; no CLI is invoked.
        f=Fixture(self.base/'Model fixture');r=f.repo
        try:
            run=f.run()
            async def transport(text,task,key):
                await asyncio.sleep(0)
                return {'raw':canonical(json.loads(text.split('\n',1)[1]) if key else f.response(task)),'session_id':uid()}
            runner=Runner(r,transport=transport);runner.queue();await runner.pump_task
            self.assertEqual(r.one('SELECT state FROM runs')['state'],'completed')
            first=r.one('SELECT * FROM assessments LIMIT 1');t=r.one('SELECT * FROM tasks WHERE id=?',(first['task_id'],))
            results.accept(r,t['id'],f.response(t),origin='revision',parent_id=first['id'],author='Synthetic revision')
            backup=r.backup();restored=storage.restore(backup['path'],self.base/'Model recovered.syntaxlibrary')
            self.assertTrue(storage.verify(restored['path'])['ok'])
            attempt=r.one("SELECT * FROM attempts WHERE kind='participant' AND state='valid' LIMIT 1")
            r.db.execute('UPDATE attempts SET raw_response_asset_id=? WHERE id=?',(r.asset('```json\n{}\n```'),attempt['id']));r.db.commit()
            with self.assertRaises(ValueError):r.backup(self.base/'Bad snapshot')
            self.assertFalse((self.base/'Bad snapshot').exists())
        finally:f.close()
    async def test_create_open_and_lock_failure_keeps_current_library(self):
        first=self.app.repo.root;pid=research.save_record(self.app.repo,'projects',{'name':'Kept project'})['id'];second=self.base/'Second.syntaxlibrary'
        created=await self.app.call('library_create',{'path':str(second),'name':'Separate study'});self.assertEqual(created['name'],'Separate study');self.assertEqual(self.app.snapshot()['projects'],[])
        await self.app.call('library_open',{'path':str(first)});self.assertEqual(self.app.snapshot()['projects'][0]['id'],pid)
        locked=Repository(second)
        try:
            with self.assertRaisesRegex(ValueError,'already open'):await self.app.call('library_open',{'path':str(second)})
            self.assertEqual(self.app.repo.root,first)
        finally:locked.close()
    async def test_open_missing_incompatible_and_backup_keep_existing(self):
        first=self.app.repo.root;missing=self.base/'Missing.syntaxlibrary'
        with self.assertRaisesRegex(ValueError,'complete Syntax'):await self.app.call('library_open',{'path':str(missing)})
        self.assertFalse(missing.exists());self.assertEqual(self.app.repo.root,first)
        backup=await self.app.call('backup',{})
        with self.assertRaisesRegex(ValueError,'Restore this backup'):await self.app.call('library_open',{'path':backup['path']})
    async def test_move_switch_restore_rename_and_persisted_backup_settings(self):
        old=self.app.repo.root
        moved=await self.app.call('library_move',{'destination':str(self.base/'Moved.syntaxlibrary')});self.assertEqual(str(self.app.repo.root),moved['path']);self.assertTrue(old.exists())
        await self.app.call('library_rename',{'name':'Longitudinal study'});self.assertEqual((await self.app.call('storage_status',{}))['name'],'Longitudinal study')
        await self.app.call('storage_configure',{'automatic_enabled':False})
        backup=await self.app.call('backup',{});restored=await self.app.call('library_restore',{'source':backup['path'],'destination':str(self.base/'Recovered.syntaxlibrary')})
        self.assertEqual(str(self.app.repo.root),moved['path'])
        await self.app.call('library_open',{'path':restored['path']});self.assertEqual((await self.app.call('storage_status',{}))['name'],'Longitudinal study')

if __name__=='__main__':unittest.main()
