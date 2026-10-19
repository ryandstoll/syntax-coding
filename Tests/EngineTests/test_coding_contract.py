"""Wire contract and local linkage regressions. Fictional text, no model calls."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import canonical,digest,atomic,uid,now
from coding_contract import LEGACY,CURRENT,prompt_contract,schema_contract
import codebooks,planning,results,exporting,library_storage
from execution import Runner

def legacy_run(f):
    """Emulate a producer from before v2 using its preserved assembler/schema."""
    old=codebooks.detail(f.repo,f.book['dimension_id'])['versions'][0]
    master=old['master_prompt'].replace('Coding contract: syntax-assessment-v2\n','').replace('EX-1-P1','EX-1-LEGACY')
    book=codebooks.save(f.repo,{'dimension_key':'EX','name':'Example dimension','codebook_version':'EX-1','prompt_version':'EX-1-LEGACY','master_prompt':master,'codes':[{'key':'EXAMPLE','label':'Example','definition':'Synthetic transport fixture; no scientific coding.'}],'ordering':'source-code-remainder'})
    with patch.object(planning,'require_current'),patch.object(planning,'context_input',planning.legacy_context_input):
        value=f.run(prompt_ids=[book['prompt_version_id']])
    r=f.repo;run=r.one('SELECT * FROM runs WHERE id=?',(value['run_id'],));plan=json.loads(run['configuration_snapshot_json']);plan['version']=1;plan.pop('coding_contract')
    for target in plan['targets']:target.pop('coding_contract')
    snapshot=r.root/'Runs'/run['id']/'Engine Snapshot/execution.py'
    snapshot.write_bytes(snapshot.read_bytes()+b'\n# Synthetic legacy engine revision\n');plan['engine_hashes']['execution.py']=digest(snapshot.read_bytes())
    r.db.execute('UPDATE runs SET configuration_snapshot_json=? WHERE id=?',(canonical(plan),run['id']));r.db.commit();atomic(r.root/'Runs'/run['id']/'Frozen Plan.json',canonical(plan))
    return r.one('SELECT * FROM runs WHERE id=?',(run['id'],))

class ContractTests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/'Verification/Test Work';parent.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=parent);self.f=Fixture(self.temp.name);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def test_current_request_omits_stored_identities_and_preserves_exact_text(self):
        prepared=self.r.rows('SELECT * FROM prepared_inputs');before={x['input_asset_id']:self.r.read_asset(x['input_asset_id']) for x in prepared}
        run=self.f.run();tasks=self.r.rows('SELECT * FROM tasks ORDER BY input_order')
        for t in tasks:
            d=planning.task_data(self.r,t['id']);text=self.r.read_asset(t['input_text_asset_id']).decode();master=self.r.read_asset(self.r.one('SELECT master_prompt_asset_id FROM prompt_versions')['master_prompt_asset_id'])
            self.assertEqual(self.r.read_asset(t['complete_request_asset_id']),master+b'\n\n'+text.encode())
            self.assertNotIn(d['source_transcript_id'],text);self.assertNotIn(d['block_label'],text)
            for speaker in self.r.rows('SELECT id FROM speakers'):self.assertNotIn(speaker['id'],text)
            for key in ['transcript_id:','focal_block_id:','Block ID:','Speaker ID:','Synthetic participant','Synthetic guide']:self.assertNotIn(key,text)
            self.assertIn(''.join('['+s['sentence_label']+'] '+s['full_text'] for s in d['sentences']),text)
            for c in self.r.rows('SELECT b.full_text FROM task_context c JOIN blocks b ON b.id=c.block_id WHERE c.task_id=?',(t['id'],)):self.assertIn(c['full_text'],text)
            self.assertEqual(d['coding_contract'],CURRENT);self.assertEqual(set(d['expected']),{'dimension_id','codebook_version'})
        for key,value in before.items():self.assertEqual(self.r.read_asset(key),value)
    def test_nonstandard_context_has_ordered_request_scoped_speaker_labels(self):
        prep=self.r.one('SELECT * FROM preparations');block=self.r.one('SELECT b.*,s.role FROM blocks b JOIN speakers s ON s.id=b.speaker_id WHERE b.sequence=4')
        text,context=planning.context_input(self.r,prep,block,2,1)
        self.assertEqual([x['sequence'] for x in context],[2,3,5])
        self.assertIn('Speaker: Speaker 1\nRole: Participant',text);self.assertIn('Speaker: Speaker 2\nRole: Guide',text)
        self.assertIn('<following_blocks>\nSpeaker: Speaker 2',text)
        text,_=planning.context_input(self.r,prep,block,0,0);self.assertIn('<preceding_blocks>\nNONE',text);self.assertIn('<following_blocks>\nNONE',text)
    def test_text_is_not_redacted(self):
        self.f.record['segments'][1]['text']='Morgan at Evergreen helped me.  I tried again.';self.f.write()
        import importing
        prep=importing.import_transcript(self.r,self.f.request);self.f.run(preparation_ids=[prep['preparation_id']])
        t=self.r.one('SELECT * FROM tasks ORDER BY input_order');text=self.r.read_asset(t['input_text_asset_id']).decode()
        self.assertIn('Morgan at Evergreen helped me.',text)
    def test_new_model_run_rejects_legacy_prompt_before_allocating_run(self):
        run=legacy_run(self.f);prompt=self.r.one('SELECT c.prompt_version_id FROM run_targets rt JOIN configurations c ON c.id=rt.configuration_id WHERE rt.run_id=?',(run['id'],))
        old=set((self.r.root/'Runs').iterdir())
        with self.assertRaisesRegex(ValueError,'previous request format'):self.f.run(prompt_ids=[prompt['prompt_version_id']])
        self.assertEqual(old,set((self.r.root/'Runs').iterdir()));self.assertEqual(self.r.one('SELECT count(*) n FROM runs')['n'],1)
    def test_validator_enforces_each_frozen_shape_and_never_repairs(self):
        from validation import validate
        self.f.run();t=self.r.one('SELECT * FROM tasks ORDER BY input_order');d=planning.task_data(self.r,t['id']);obj=self.f.response(t)
        for raw in [canonical(obj|{'transcript_id':'extra'}),canonical(obj|{'request_id':'extra'}),'```json\n'+canonical(obj)+'\n```',canonical(obj)+canonical(obj),canonical(obj|{'dimension_id':'WRONG'})]:
            with self.assertRaises(ValueError):validate(raw,d['expected'],d['sentences'],['EXAMPLE'])
        self.assertEqual(validate(canonical(obj),d['expected'],d['sentences'],['EXAMPLE']),obj)
        legacy={'transcript_id':'T001','focal_block_id':'B002'}|d['expected']
        with self.assertRaises(ValueError):validate(canonical(obj),legacy,d['sentences'],['EXAMPLE'])
        self.assertEqual(validate(canonical(legacy|{'outcome':obj['outcome'],'assignments':obj['assignments']}),legacy,d['sentences'],['EXAMPLE'])['transcript_id'],'T001')
    def test_schema_and_prompt_contract_validation(self):
        for contract,size in [(LEGACY,6),(CURRENT,4)]:
            schema=codebooks.output_schema('EX','EX-1',['EXAMPLE'],contract);self.assertEqual(schema_contract(schema),contract);self.assertEqual(len(schema['required']),size)
        with self.assertRaises(ValueError):prompt_contract('Coding contract: unknown')
        with self.assertRaises(ValueError):prompt_contract('Coding contract: syntax-assessment-v2\nReturn transcript_id')
        with self.assertRaises(ValueError):schema_contract({'required':[]})
    def test_loc_update_keeps_codebook_and_old_prompt_exact(self):
        import subprocess
        old=(ROOT/'Tests/Fixtures/LOC-0.3-P1.txt').read_text()
        new=(ROOT/'Resources/LOC-0.3 Master Prompt.txt').read_text()
        self.assertIn('Master prompt version: LOC-0.3-P2',new)
        self.assertEqual(old.split('<codebook>',1)[1].split('</codebook>',1)[0],new.split('<codebook>',1)[1].split('</codebook>',1)[0])
        first=codebooks.save(self.r,codebooks.inspect_prompt(old)|{'name':'Locus of Control'})
        saved=self.r.one('SELECT * FROM prompt_versions WHERE id=?',(first['prompt_version_id'],))
        second=codebooks.save(self.r,codebooks.inspect_prompt(new)|{'name':'Locus of Control'})
        self.assertEqual(first['codebook_version_id'],second['codebook_version_id']);self.assertEqual(self.r.one('SELECT * FROM prompt_versions WHERE id=?',(first['prompt_version_id'],)),saved)
    def test_context_root_is_shared_across_libraries_and_does_not_leak_library_name(self):
        import os
        from coding_contract import working_directory
        with patch.dict(os.environ,{'SYNTAX_CODER_CONTEXT_ROOT':str(Path(self.temp.name)/'Neutral Context')}):
            run=self.f.run();plan=json.loads(self.r.one('SELECT configuration_snapshot_json FROM runs')['configuration_snapshot_json'])
            self.assertEqual(plan['working_directory'],str(working_directory(self.r)));self.assertNotIn('Workspace.syntaxlibrary',plan['working_directory'])

class ContractExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        parent=ROOT/'Verification/Test Work';parent.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=parent);self.f=Fixture(self.temp.name);self.r=self.f.repo
    async def asyncTearDown(self):self.f.close();self.temp.cleanup()
    async def test_out_of_order_retries_raw_export_and_local_linkage(self):
        run=self.f.run(concurrency=2);seen=[];counts={};smokes=[]
        async def transport(text,task,key):
            if key:smokes.append((key,text));obj=json.loads(text.split('\n',1)[1])
            else:
                n=task['input_order'];counts[n]=counts.get(n,0)+1;seen.append((task['id'],text))
                if n==2 and counts[n]==1:raise ConnectionError('Synthetic transient failure')
                await asyncio.sleep(.02 if n==1 else .001);obj=self.f.response(task)
            return {'raw':canonical(obj),'session_id':uid(),'usage':{}}
        runner=Runner(self.r,transport=transport);await runner.work(self.r.one('SELECT * FROM runs WHERE id=?',(run['run_id'],)))
        self.assertEqual(counts[2],2);self.assertEqual(len({x[1] for x in seen if x[0]==seen[1][0]}),1)
        self.assertEqual(len({x[0] for x in smokes}),2);self.assertEqual(len({x[1] for x in smokes}),1)
        for key,text in smokes:self.assertNotIn(key,text)
        for attempt in self.r.rows("SELECT * FROM attempts WHERE kind='participant' AND state='valid'"):
            raw=self.r.read_asset(attempt['raw_response_asset_id']);self.assertEqual(json.loads(raw),self.f.response(self.r.one('SELECT * FROM tasks WHERE id=?',(attempt['task_id'],))))
            self.assertEqual(len(json.loads(raw)),4)
        target=self.r.one('SELECT * FROM run_targets');folder=self.r.root/'Runs'/run['run_id']/'Targets'/target['id']
        values=[json.loads(x) for x in (folder/'Results.jsonl').read_text().splitlines()];index=[json.loads(x) for x in (folder/'Result Index.jsonl').read_text().splitlines()]
        self.assertEqual(len(values),4);self.assertTrue(all(len(x)==4 for x in values));self.assertEqual([x['focal_block_id'] for x in index],['B002','B004','B006','B008'])
        destination=Path(self.temp.name)/'Export';exporting.export(self.r,{'filters':{'run_id':run['run_id']},'destination':str(destination)})
        assessments=[json.loads(x) for x in (destination/'Assessments.jsonl').read_text().splitlines()];self.assertEqual(len(assessments),4);self.assertTrue(all(x['block_id'] for x in assessments));self.assertTrue(library_storage.verify(self.r.root)['ok'])
    async def test_legacy_resume_recovers_success_and_keeps_original_contract(self):
        run=legacy_run(self.f);tasks=self.r.rows('SELECT * FROM tasks ORDER BY input_order');first=tasks[0];aid=uid();rel=Path('Runs')/run['id']/'Attempts'/aid;folder=self.r.root/rel;folder.mkdir(parents=True)
        raw=canonical(self.f.response(first));atomic(folder/'Final.txt',raw)
        self.r.insert('attempts',id=aid,run_id=run['id'],task_id=first['id'],kind='participant',number=1,session_id=uid(),runtime_relative_path=str(rel),dispatch_at=now(),started_at=now(),state='running');self.r.db.commit()
        dispatched=[]
        async def transport(text,task,key):
            obj=json.loads(text.split('\n',1)[1]) if key else self.f.response(task)
            if task:dispatched.append(task['id']);self.assertIn('transcript_id:',text);self.assertEqual(len(obj),6)
            return {'raw':canonical(obj),'session_id':uid(),'usage':{}}
        runner=Runner(self.r,transport=transport);runner.recover(run['id']);runner.recover(run['id'])
        await runner.work(self.r.one('SELECT * FROM runs WHERE id=?',(run['id'],)))
        self.assertNotIn(first['id'],dispatched);self.assertEqual(len(dispatched),3);self.assertEqual(self.r.one('SELECT count(*) n FROM assessments')['n'],4)
        self.assertEqual((folder/'Final.txt').read_text(),raw);self.assertTrue(self.r.one("SELECT sequence FROM events WHERE kind='legacy_contract_continuation'"));self.assertTrue(library_storage.verify(self.r.root)['ok'])
    async def test_changed_frozen_schema_stops_before_any_dispatch(self):
        run=self.f.run();target=self.r.one('SELECT * FROM run_targets');schema=self.r.root/'Runs'/run['run_id']/'Targets'/target['id']/'Output Schema.json';schema.write_text('{}')
        async def transport(*args):self.fail('No attempt should be dispatched')
        with self.assertRaisesRegex(ValueError,'schema changed'):await Runner(self.r,transport=transport).work(self.r.one('SELECT * FROM runs WHERE id=?',(run['run_id'],)))

    async def test_malformed_smoke_schema_is_saved_as_failure_without_dispatch(self):
        value=self.f.run();run=self.r.one('SELECT * FROM runs WHERE id=?',(value['run_id'],))
        async def transport(*args):self.fail('Malformed schema must not reach a coder')
        result=await Runner(self.r,transport=transport).invocation(run,smoke_key='SYNTHETIC_INVALID',schema='{}',smoke_text='Synthetic only')
        self.assertEqual(result['state'],'request_failed');attempt=self.r.one('SELECT * FROM attempts');self.assertIsNone(attempt['raw_response_asset_id'])
        saved=json.loads((self.r.root/attempt['runtime_relative_path']/'Attempt.json').read_text());self.assertEqual(saved['state'],'request_failed');self.assertIsNone(saved['coding_contract'])
    async def test_legacy_security_change_stops_before_any_dispatch(self):
        run=legacy_run(self.f);plan=json.loads(run['configuration_snapshot_json']);snapshot=self.r.root/'Runs'/run['id']/'Engine Snapshot/execution.py'
        snapshot.write_text(snapshot.read_text().replace("'features.apps':False","'features.apps':True"));plan['engine_hashes']['execution.py']=digest(snapshot.read_bytes());run['configuration_snapshot_json']=canonical(plan)
        async def transport(*args):self.fail('Incompatible security must not dispatch')
        with self.assertRaisesRegex(ValueError,'security profile is incompatible'):await Runner(self.r,transport=transport).work(run)
