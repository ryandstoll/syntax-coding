"""Real replication service, synthetic local transport, no research/cloud/model calls."""
import asyncio,json,shutil,tempfile,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from repository import Repository
from common import atomic,canonical,digest
import library_sync as sync,research,results,library_storage
from execution import Runner

class CloudSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.base=Path(self.temp.name);self.f=Fixture(self.base/'A');self.a=self.f.repo
        self.b=Repository(self.base/'B.syntaxlibrary');sync.enable(self.a);sync.enable(self.b,sync.status(self.a)['workspace']);self.deliver(self.a,self.b)
    def tearDown(self):self.f.close();self.b.close();self.temp.cleanup()
    def deliver(self,a,b,reverse=False):
        sync.capture(a);packets=sync.pending(a)['packets']
        for p in list(reversed(packets)) if reverse else packets:
            for blob in p['blobs']:
                target=sync.directory(b)/'Blobs'/blob['id'];atomic(target,Path(blob['path']).read_bytes())
            path=sync.directory(b)/('Incoming-'+p['id']+'.json');atomic(path,Path(p['path']).read_bytes());sync.receive(b,path)
        return packets
    def test_person_role_edit_replicates_without_changing_session_roles(self):
        old=self.b.rows('SELECT * FROM session_people')
        research.set_person_role(self.a,{'id':self.f.person,'role':'guide'});self.deliver(self.a,self.b)
        self.assertEqual(self.b.one('SELECT role FROM people WHERE id=?',(self.f.person,))['role'],'guide')
        self.assertEqual(self.b.rows('SELECT * FROM session_people'),old)
        self.assertTrue(library_storage.verify(self.b.root)['ok'])
    def test_initial_library_exact_text_and_no_credentials(self):
        for table in ['people','projects','sentences','blocks','prompt_versions','preparations']:
            self.assertEqual(sorted(map(canonical,self.a.rows('SELECT * FROM '+table))),sorted(map(canonical,self.b.rows('SELECT * FROM '+table))))
        self.a.set_setting('codex_path','SECRET-DEVICE-PATH');sync.capture(self.a)
        self.assertNotIn('SECRET-DEVICE-PATH',''.join(Path(p['path']).read_text() for p in sync.pending(self.a)['packets']))
        self.assertTrue(library_storage.verify(self.b.root)['ok'])
    def test_duplicate_reversed_packets_and_restart(self):
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'New name'});self.deliver(self.a,self.b,True);self.deliver(self.a,self.b,True)
        self.assertEqual(self.b.one('SELECT display_name FROM people WHERE id=?',(self.f.person,))['display_name'],'New name')
        root=self.b.root;self.b.close();self.b=Repository(root);self.deliver(self.a,self.b)
        self.assertEqual(sync.status(self.b)['conflicts'],[])
    def test_independent_fields_merge_and_conflict_resolution_converges(self):
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'Name on A'});sync.capture(self.a)
        research.save_record(self.b,'people',{'id':self.f.person,'display_name':'Synthetic participant','notes':'Notes on B'});sync.capture(self.b)
        self.deliver(self.a,self.b);self.deliver(self.b,self.a)
        for r in [self.a,self.b]:
            row=r.one('SELECT * FROM people WHERE id=?',(self.f.person,));self.assertEqual(row['display_name'],'Name on A');self.assertEqual(row['notes'],'Notes on B');self.assertFalse(sync.status(r)['conflicts'])
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'First alternative'});sync.capture(self.a)
        research.save_record(self.b,'people',{'id':self.f.person,'display_name':'Second alternative'});sync.capture(self.b)
        self.deliver(self.a,self.b);self.deliver(self.b,self.a)
        conflict=sync.status(self.a)['conflicts'][0];chosen=next(x for x in conflict['alternatives'] if x['value']['display_name']=='Second alternative')
        sync.resolve(self.a,conflict['id'],chosen['id']);self.deliver(self.a,self.b)
        self.assertFalse(sync.status(self.b)['conflicts']);self.assertEqual(self.b.one('SELECT display_name FROM people WHERE id=?',(self.f.person,))['display_name'],'Second alternative')
    def test_remote_queued_run_never_dispatches_or_accepts_control(self):
        rid=self.f.run()['run_id'];self.deliver(self.a,self.b)
        self.assertFalse(self.b.one('SELECT * FROM run_ownership WHERE run_id=?',(rid,))['device_id']==self.b.device['id'])
        runner=Runner(self.b);asyncio.run(runner.pump());self.assertFalse(self.b.one('SELECT id FROM attempts'))
        for action in ['resume','pause','stop','cancel']:
            with self.assertRaisesRegex(ValueError,'originating|executes'):runner.action(rid,action)
        self.assertEqual(self.b.one('SELECT state FROM runs WHERE id=?',(rid,))['state'],'queued')
    def test_complete_assessments_assignments_evidence_and_raw_artifacts(self):
        rid=self.f.run(manual=True)['run_id']
        for task in self.a.rows('SELECT * FROM tasks ORDER BY input_order'):results.accept(self.a,task['id'],self.f.response(task),origin='manual',author='Synthetic researcher')
        self.a.db.execute("UPDATE runs SET state='completed' WHERE id=?",(rid,));self.a.db.commit();results.select_first(self.a,rid)
        self.deliver(self.a,self.b)
        self.assertEqual(results.descriptives(self.b,{})['assignment_count'],4);self.assertTrue(library_storage.verify(self.b.root)['ok'])
        self.assertEqual(results.detail(self.a,self.a.one('SELECT id FROM assessments')['id'])['assignments'],results.detail(self.b,self.a.one('SELECT id FROM assessments')['id'])['assignments'])
    def test_missing_or_corrupt_chunk_preserves_database(self):
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'Later'});sync.capture(self.a)
        packets=sync.pending(self.a)['packets'];p=packets[0]
        for b in p['blobs']:atomic(sync.directory(self.b)/'Blobs'/b['id'],b'corrupt')
        incoming=sync.directory(self.b)/'Incoming-bad.json';atomic(incoming,Path(p['path']).read_bytes());before=self.b.rows('SELECT * FROM people')
        with self.assertRaises(ValueError):sync.receive(self.b,incoming)
        self.assertEqual(self.b.rows('SELECT * FROM people'),before)
    def test_device_settings_and_runtime_files_not_synchronized(self):
        rid=self.f.run()['run_id'];p=self.a.root/'Runs'/rid/'Attempts'/'fake'/'state'/'auth.json';atomic(p,'DO-NOT-SYNC')
        self.deliver(self.a,self.b)
        self.assertFalse((self.b.root/p.relative_to(self.a.root)).exists())
        self.assertFalse(sync.allowed_file('Runs/../Research.sqlite'));self.assertFalse(sync.allowed_file('Device Identity.json'))
    def test_invalid_immutable_change_and_focal_span_rejected(self):
        op={'id':'00000000-0000-0000-0000-000000000001','table':'sentences','key':sync.row_key(self.a,'sentences',self.a.one('SELECT * FROM sentences')),'value':None,'parents':[]}
        with self.assertRaisesRegex(ValueError,'cannot be removed'):sync.check_operation(self.a,op)
    def test_local_event_sequences_are_remapped_without_loss(self):
        self.a.event('from_a');self.b.event('from_b');self.deliver(self.a,self.b);self.deliver(self.b,self.a);self.deliver(self.a,self.b)
        for r in [self.a,self.b]:
            kinds=[x['kind'] for x in r.rows('SELECT * FROM events')];self.assertEqual(kinds.count('from_a'),1);self.assertEqual(kinds.count('from_b'),1)
    def test_model_originals_sessions_tokens_and_completed_artifacts_survive(self):
        rid=self.f.run(concurrency=2)['run_id']
        async def transport(text,task,key):
            return {'raw':canonical(self.f.response(task)) if task else text.split('\n',1)[1],'session_id':__import__('common').uid(),'usage':{'input_tokens':100,'cached_input_tokens':20,'output_tokens':12,'reasoning_tokens':5}}
        asyncio.run(Runner(self.a,transport=transport).work(self.a.one('SELECT * FROM runs WHERE id=?',(rid,))))
        from unittest.mock import patch
        expected=[row['id'] for row in self.a.rows("SELECT id FROM assessments WHERE origin='model'")]
        self.assertEqual(len(expected),4)
        with patch.object(results,'assessment_data',wraps=results.assessment_data) as reads:
            self.deliver(self.a,self.b)
            self.assertCountEqual([call.args[1] for call in reads.call_args_list],expected)
            reads.reset_mock()
            self.assertTrue(library_storage.verify(self.b.root)['ok'])
            self.assertCountEqual([call.args[1] for call in reads.call_args_list],expected)
        self.assertEqual(self.a.rows('SELECT * FROM attempts ORDER BY id'),self.b.rows('SELECT * FROM attempts ORDER BY id'))
        self.assertEqual(self.a.rows('SELECT * FROM assessments ORDER BY id'),self.b.rows('SELECT * FROM assessments ORDER BY id'))
        source=self.a.root/'Runs'/rid/'Run Manifest.json';self.assertEqual(source.read_bytes(),(self.b.root/source.relative_to(self.a.root)).read_bytes())
    def test_export_on_a_replica_does_not_create_cloud_changes(self):
        import exporting
        before=len(sync.pending(self.b)['packets']);exporting.export(self.b,{'kind':'research','destination':str(self.base/'Export'),'filters':{}})
        sync.capture(self.b);self.assertEqual(len(sync.pending(self.b)['packets']),before)
    def test_sync_journal_and_conflicts_survive_verified_backup_restore(self):
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'A'});sync.capture(self.a)
        research.save_record(self.b,'people',{'id':self.f.person,'display_name':'B'});sync.capture(self.b);self.deliver(self.a,self.b)
        before=sync.status(self.b)['conflicts'];backup=self.b.backup();restored=library_storage.restore(backup['path'],self.base/'Recovered.syntaxlibrary');other=Repository(restored['path'])
        try:
            self.assertEqual(sync.status(other)['conflicts'],before)
            c=before[0];sync.resolve(other,c['id'],c['alternatives'][0]['id']);self.assertFalse(sync.status(other)['conflicts'])
            self.assertTrue(library_storage.verify(other.root)['ok'])
        finally:other.close()
    def test_atomic_incoming_failure_and_interrupted_file_application(self):
        from unittest.mock import patch
        research.save_record(self.a,'people',{'id':self.f.person,'display_name':'After capture'});sync.capture(self.a)
        p=sync.pending(self.a)['packets'][-1];incoming=sync.directory(self.b)/'Incoming-failure.json'
        for b in p['blobs']:atomic(sync.directory(self.b)/'Blobs'/b['id'],Path(b['path']).read_bytes())
        atomic(incoming,Path(p['path']).read_bytes());before=self.b.rows('SELECT * FROM people')
        with patch('library_sync.write_row',side_effect=OSError('Synthetic disk failure')):
            with self.assertRaisesRegex(OSError,'disk failure'):sync.receive(self.b,incoming)
        self.assertEqual(before,self.b.rows('SELECT * FROM people'));self.assertFalse((sync.directory(self.b)/'Apply.json').exists())
        sync.accept_pending(self.b);self.assertEqual(self.b.one('SELECT display_name FROM people WHERE id=?',(self.f.person,))['display_name'],'After capture')
        name=next(k for t,k in sync.current(self.b) if t=='@files' and k.startswith('Assets/'))
        previous=sync.file_value(self.b,name);atomic(sync.directory(self.b)/'Apply.json',canonical({'id':'uncommitted','files':[{'name':name,'before':previous,'after':previous}]}))
        root=self.b.root;self.b.close();self.b=Repository(root);self.assertFalse((sync.directory(self.b)/'Apply.json').exists());self.assertTrue(library_storage.verify(root)['ok'])
    def test_remote_run_actions_cannot_bypass_native_controls(self):
        from server import Application
        rid=self.f.run()['run_id'];self.deliver(self.a,self.b);root=self.b.root;self.b.close()
        app=Application(root,ROOT/'Resources')
        try:
            for action in ['pause','resume','cancel','stop']:
                with self.assertRaisesRegex(ValueError,'executes'):asyncio.run(app.call('run_action',{'run_id':rid,'action':action}))
            self.assertEqual(app.repo.one('SELECT state FROM runs WHERE id=?',(rid,))['state'],'queued')
        finally:app.repo.close();self.b=Repository(root)
    def test_shared_mutations_fail_closed_without_an_edit_reservation(self):
        from server import Application
        root=self.b.root;self.b.close();app=Application(root,ROOT/'Resources')
        atomic(root/'Workspace Sync/Cloud Connection.json',canonical({'shared':True,'enabled':True,'scope':'shared'}))
        try:
            with self.assertRaisesRegex(ValueError,'Reserve editing'):asyncio.run(app.call('save_record',{'kind':'people','fields':{'display_name':'Blocked'}}))
            self.assertIsInstance(asyncio.run(app.call('snapshot',{})),dict)
        finally:app.repo.close();self.b=Repository(root)
