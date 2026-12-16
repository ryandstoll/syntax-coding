"""Synthetic end-to-end tests of the real Syntax services, without model calls."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
from repository import Repository
from common import canonical,now,uid,digest,atomic
import importing,research,codebooks,planning,results,exporting
from execution import Runner

class Fixture:
    def __init__(self,root):
        self.root=Path(root);self.repo=Repository(self.root/'Workspace.syntaxlibrary')
        self.project=research.save_record(self.repo,'projects',{'name':'Synthetic research','project_code':'SYN'})['id']
        self.person=research.save_record(self.repo,'people',{'display_name':'Synthetic participant'})['id']
        self.guide=research.save_record(self.repo,'people',{'display_name':'Synthetic guide','role':'guide'})['id']
        prompt='Master prompt version: EX-1-P1\nDimension ID: EX\nCodebook version: EX-1\nContext policy: preceding=1; following=0\nCoding contract: syntax-assessment-v2\n\nSynthetic test codebook.\ncode must be one of:\n- EXAMPLE\n\nSort assignments by:\n1. Their earliest supporting sentence.\n2. The code order listed above.\n3. Their remaining supporting sentence IDs in source order.\n'
        self.book=codebooks.save(self.repo,{'dimension_key':'EX','name':'Example dimension','codebook_version':'EX-1','prompt_version':'EX-1-P1','master_prompt':prompt,'codes':[{'key':'EXAMPLE','label':'Example','definition':'Synthetic transport fixture; no scientific coding.'}],'ordering':'source-code-remainder'})
        research.permit(self.repo,self.project,self.book['codebook_version_id'])
        self.source=self.root/'Transcript.verbatim';self.source.mkdir()
        self.record={'schemaVersion':1,'id':uid(),'title':'Synthetic session','sourceHash':'a'*64,'speakers':[{'id':'G','name':'Guide','role':'Interviewer'},{'id':'P','name':'Participant','role':'Participant'}],'segments':[],'metadata':{}}
        for i in range(8):self.record['segments'].append({'id':'SEG'+str(i),'turnID':'TURN'+str(i),'speakerID':'P' if i%2 else 'G','text':'I chose 🧭 to act.  I asked for help.\nI tried again.' if i%2 else 'What happened?','start':i*10,'end':i*10+9})
        self.write()
        self.request={'path':str(self.source),'project_id':self.project,'session_title':'Synthetic session','speakers':{'G':{'role':'guide','person_id':self.guide},'P':{'role':'participant','person_id':self.person}},'confirmed_content':True}
        self.imported=importing.import_transcript(self.repo,self.request)
    def write(self):atomic(self.source/'Project.json',canonical(self.record))
    def run(self,**changes):return planning.freeze(self.repo,{'project_id':self.project,'preparation_ids':[self.imported['preparation_id']],'prompt_ids':[self.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':8}|changes)
    def response(self,task):
        d=planning.task_data(self.repo,task['id']);n=task['input_order'];assign=[{'code':'EXAMPLE','source_sentence_ids':['S001']},{'code':'EXAMPLE','source_sentence_ids':['S003']}] if n<=2 else []
        return d['expected']|{'outcome':'Codes Assigned' if n<=2 else 'No Applicable Code' if n==3 else 'Insufficient Evidence','assignments':assign}
    def close(self):self.repo.close()
class PipelineTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification'/'Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.fixture=Fixture(self.temp.name);self.repo=self.fixture.repo
    def tearDown(self):self.fixture.close();self.temp.cleanup()
    def test_deleted_dimension_retains_historical_results_and_blocks_new_runs(self):
        f=self.fixture;run=f.run(manual=True)
        tasks=self.repo.rows('SELECT * FROM tasks ORDER BY input_order')
        for task in tasks:results.accept(self.repo,task['id'],f.response(task),origin='manual',author='Synthetic tester')
        results.select_first(self.repo,run['run_id'])
        before={table:self.repo.rows('SELECT * FROM '+table+' ORDER BY id') for table in ['run_targets','assessments','assignments','codebook_versions','prompt_versions']}
        codebooks.set_deleted(self.repo,f.book['dimension_id'],True)
        for table,rows in before.items():self.assertEqual(self.repo.rows('SELECT * FROM '+table+' ORDER BY id'),rows)
        self.assertEqual(len(results.listing(self.repo)['rows']),4)
        with self.assertRaisesRegex(ValueError,'Restore this deleted dimension'):f.run(manual=True)
        codebooks.set_deleted(self.repo,f.book['dimension_id'],False)
        self.assertEqual(f.run(manual=True)['tasks'],4)
    def test_export_and_results_share_version_scope_including_unassessed_tasks(self):
        f=self.fixture
        master=codebooks.detail(self.repo,f.book['dimension_id'])['versions'][0]['master_prompt']
        other=codebooks.save(self.repo,codebooks.inspect_prompt(master.replace('EX-1','EX-2')))
        run=f.run(manual=True)
        task=self.repo.one('SELECT * FROM tasks ORDER BY input_order')
        results.accept(self.repo,task['id'],f.response(task),origin='manual',author='Tester')
        results.select_first(self.repo,run['run_id'])
        for scope in [{},{'run_id':run['run_id']}]:
            for book,count in [(f.book,1),(other,0)]:
                filters=scope|{'codebook_version_id':book['codebook_version_id']}
                self.assertEqual(results.listing(self.repo,filters)['total'],count)
                _,tables=exporting.collect(self.repo,filters)
                self.assertEqual(len(tables['Assessments']),count)
                self.assertEqual(len(tables['TaskStatus']),4*count)
        destination=Path(self.temp.name)/'Filtered'
        filters={'codebook_version_id':other['codebook_version_id']}
        exporting.export(self.repo,{'destination':str(destination),'filters':filters})
        self.assertEqual(json.loads((destination/'Export Manifest.json').read_text())['scope'],filters)
        self.assertEqual((destination/'Assessments.jsonl').read_text(),'')

    def test_export_checks_the_selected_assessments_request_asset(self):
        run=self.fixture.run()
        task=self.repo.one('SELECT * FROM tasks ORDER BY input_order')
        results.accept(self.repo,task['id'],self.fixture.response(task),origin='manual',author='Tester')
        scope={'run_id':run['run_id']}
        self.assertEqual(len(exporting.collect(self.repo,scope)[1]['Assessments']),1)
        asset=self.repo.one('SELECT relative_path FROM assets WHERE id=?',(task['complete_request_asset_id'],))
        (self.repo.root/asset['relative_path']).write_text('Damaged synthetic request')
        with self.assertRaisesRegex(ValueError,'integrity check'):
            exporting.collect(self.repo,scope)

    def test_import_lossless_and_duplicate(self):
        f=self.fixture;data=importing.preview(self.repo,f.source);self.assertEqual(data['passage_count'],8)
        blocks=self.repo.rows('SELECT * FROM blocks ORDER BY sequence');self.assertEqual(len(blocks),8);text=f.record['segments'][1]['text'];self.assertEqual(blocks[1]['full_text'],text)
        spans=self.repo.rows('SELECT * FROM sentences WHERE block_id=? ORDER BY sequence',(blocks[1]['id'],));self.assertEqual(''.join(s['full_text'] for s in spans),text)
        self.assertTrue(all(text[s['start_character']:s['end_character']]==s['full_text'] for s in spans))
        again=importing.import_transcript(self.repo,f.request);self.assertTrue(again['reused']);self.assertEqual(again['preparation_id'],f.imported['preparation_id'])
        f.record['segments'][1]['text']='Changed source. Different wording.';f.write();changed=importing.import_transcript(self.repo,f.request)
        self.assertNotEqual(changed['preparation_id'],f.imported['preparation_id']);self.assertEqual(self.repo.one('SELECT count(*) n FROM transcript_revisions')['n'],2);self.assertEqual(self.repo.one('SELECT full_text FROM blocks WHERE id=?',(blocks[1]['id'],))['full_text'],text)
    def test_edited_order_and_same_speaker_block_merge(self):
        f=self.fixture;f.record['turnOrder']=['TURN1','TURN3','TURN0','TURN2','TURN4','TURN5','TURN6','TURN7'];f.write()
        changed=importing.import_transcript(self.repo,f.request);blocks=self.repo.rows('SELECT * FROM blocks WHERE preparation_id=? ORDER BY sequence',(changed['preparation_id'],))
        self.assertEqual(blocks[0]['full_text'],f.record['segments'][1]['text']+'\n'+f.record['segments'][3]['text']);self.assertEqual(blocks[1]['full_text'],'What happened?\nWhat happened?\nWhat happened?')
    def test_freeze_exact_requests_and_uncapped_concurrency(self):
        f=self.fixture;r=f.run(concurrency=16);run=self.repo.one('SELECT * FROM runs WHERE id=?',(r['run_id'],));self.assertEqual(run['concurrency'],16)
        task=self.repo.one('SELECT * FROM tasks ORDER BY input_order');master=self.repo.read_asset(self.repo.one('SELECT master_prompt_asset_id FROM prompt_versions')['master_prompt_asset_id']);inputs=self.repo.read_asset(task['input_text_asset_id']);self.assertEqual(self.repo.read_asset(task['complete_request_asset_id']),master+b'\n\n'+inputs)
        self.assertEqual(r['tasks'],4);self.assertEqual(self.repo.one('SELECT count(*) n FROM task_context')['n'],4)
    def test_frozen_codebook_rejects_edit_and_prompt_only_version(self):
        f=self.fixture;old=codebooks.detail(self.repo,f.book['dimension_id']);v=old['versions'][0];self.assertEqual(len(v['codes']),1)
        req={'dimension_key':'EX','name':'Example dimension','codebook_version':'EX-1','prompt_version':'EX-1-P2','master_prompt':v['master_prompt'].replace('EX-1-P1','EX-1-P2'),'codes':[{'key':'EXAMPLE','label':'Example','definition':'Synthetic transport fixture; no scientific coding.'}],'ordering':'source-code-remainder'}
        new=codebooks.save(self.repo,req);self.assertEqual(new['codebook_version_id'],f.book['codebook_version_id']);self.assertNotEqual(new['prompt_version_id'],f.book['prompt_version_id'])
        req['codes'][0]['definition']='Changed scientific definition'
        with self.assertRaises(ValueError):codebooks.save(self.repo,req)
    def test_validator_rejects_received_json_without_repair(self):
        from validation import validate
        f=self.fixture;f.run();task=self.repo.one('SELECT * FROM tasks ORDER BY input_order');d=planning.task_data(self.repo,task['id']);obj=f.response(task)
        fn=lambda text:validate(text,d['expected'],d['sentences'],['EXAMPLE'])
        fn(canonical(obj))
        for invalid in ['```json\n'+canonical(obj)+'\n```',canonical(obj)+canonical(obj),canonical(obj).replace('"dimension_id":','"dimension_id":"duplicate","dimension_id":',1),canonical(obj|{'extra':True}),canonical(obj|{'assignments':[{'code':'EXAMPLE','source_sentence_ids':['S003','S001']}]}),canonical(obj|{'assignments':[obj['assignments'][0],obj['assignments'][0]]})]:
            with self.assertRaises(ValueError):fn(invalid)
    def test_database_writer_lock(self):
        with self.assertRaises(ValueError):Repository(self.repo.root)
    def test_manual_without_model_and_export_exact_evidence(self):
        f=self.fixture;f.record['segments'][5]['text']='=SUM(1,2)';f.write();f.imported=importing.import_transcript(self.repo,f.request);run=f.run(manual=True);tasks=self.repo.rows('SELECT t.* FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? ORDER BY t.input_order',(run['run_id'],))
        for task in tasks:results.accept(self.repo,task['id'],f.response(task),origin='manual',author='Synthetic test')
        results.select_first(self.repo,run['run_id']);self.assertEqual(self.repo.one('SELECT count(*) n FROM attempts')['n'],0)
        selected=results.listing(self.repo);self.assertEqual(selected['total'],4);self.assertEqual(results.assignments_list(self.repo,{})['total'],4);self.assertEqual(results.descriptives(self.repo,{})['codes'][0]['response_count'],2)
        first=selected['rows'][0];detail=results.detail(self.repo,first['id']);self.assertEqual(len(detail['assignments']),2)
        destination=Path(self.temp.name)/'Data';out=exporting.export(self.repo,{'destination':str(destination),'filters':{}})
        self.assertEqual(out['assessments'],4);self.assertEqual(out['assignments'],4)
        import openpyxl
        book=openpyxl.load_workbook(destination/'Results.xlsx',data_only=False);ws=book['Assessments'];headers=[c.value for c in ws[1]];col=headers.index('full_focal_text')+1;self.assertEqual(ws.cell(4,col).data_type,'s');self.assertEqual(ws.cell(4,col).value,'=SUM(1,2)');book.close()
        assignments=[json.loads(x) for x in (destination/'Assignments.jsonl').read_text().splitlines()];self.assertEqual(assignments[0]['supporting_text'],detail['assignments'][0]['supporting_text'])
        backup=self.repo.backup();self.assertTrue((Path(backup['path'])/'Backup Manifest.json').exists())
    def test_rerun_selection_does_not_fall_back(self):
        f=self.fixture;high=f.run(manual=True);tasks=self.repo.rows('SELECT * FROM tasks')
        for t in tasks:results.accept(self.repo,t['id'],f.response(t),origin='manual',author='test')
        results.select_first(self.repo,high['run_id']);low=f.run(manual=True,reasoning='low');target=self.repo.one('SELECT id FROM run_targets WHERE run_id=?',(low['run_id'],));t=self.repo.one('SELECT * FROM tasks WHERE run_target_id=? ORDER BY input_order',(target['id'],));results.accept(self.repo,t['id'],f.response(t),origin='manual',author='test');results.select_first(self.repo,low['run_id']);self.assertEqual(results.listing(self.repo)['total'],4)
        results.select_target(self.repo,target['id']);self.assertEqual(results.listing(self.repo)['total'],1)
    def test_multi_dimension_batch_and_experiment_freezing(self):
        f=self.fixture;v=codebooks.detail(self.repo,f.book['dimension_id'])['versions'][0]
        second=codebooks.save(self.repo,{'dimension_key':'EY','name':'Second','codebook_version':'EY-1','prompt_version':'EY-1-P1','master_prompt':v['master_prompt'].replace('EX','EY'),'codes':[{'key':'EYAMPLE','label':'Second','definition':'Synthetic.'}]})
        research.permit(self.repo,f.project,second['codebook_version_id']);run=f.run(prompt_ids=[f.book['prompt_version_id'],second['prompt_version_id']]);self.assertEqual(run['tasks'],8)
        exp=planning.experiments(self.repo,{'name':'Synthetic experiment','project_id':f.project,'preparation_ids':[f.imported['preparation_id']],'conditions':[{'name':'High','prompt_ids':[f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':8},{'name':'Low','prompt_ids':[f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'low','concurrency':16}],'repetitions':2})
        self.assertEqual(len(exp['run_ids']),4);self.assertEqual(self.repo.one("SELECT count(*) n FROM runs WHERE kind='experiment'")['n'],4)

    def test_frozen_source_update_is_rejected(self):
        with self.assertRaises(Exception):self.repo.db.execute("UPDATE blocks SET full_text='changed'")
    def test_descriptives_separates_coded_assessments_from_assignments(self):
        f=self.fixture
        self.assertEqual(results.descriptives(self.repo,{})['assignment_count'],0)
        run=f.run(manual=True)
        tasks=self.repo.rows('SELECT * FROM tasks ORDER BY input_order')
        assessments=[results.accept(self.repo,t['id'],f.response(t),origin='manual',author='test') for t in tasks]
        results.select_first(self.repo,run['run_id'])
        summary=results.descriptives(self.repo,{})
        self.assertEqual(summary['assessment_count'],4)
        self.assertEqual({x['outcome']:x['n'] for x in summary['outcomes']},{'Codes Assigned':2,'No Applicable Code':1,'Insufficient Evidence':1})
        self.assertEqual(summary['assignment_count'],4)
        self.assertEqual(summary['assignment_count'],results.assignments_list(self.repo,{},limit=0)['total'])
        self.assertEqual(summary['codes'][0]['response_count'],2)
        empty=results.descriptives(self.repo,{'person_id':uid()})
        self.assertEqual((empty['assessment_count'],empty['assignment_count']),(0,0))
        # A revision replaces the selected assessment; historical assignments do not inflate totals.
        replacement=f.response(tasks[0])|{'outcome':'No Applicable Code','assignments':[]}
        results.accept(self.repo,tasks[0]['id'],replacement,origin='revision',parent_id=assessments[0],author='test')
        revised=results.descriptives(self.repo,{})
        self.assertEqual((revised['assessment_count'],revised['assignment_count']),(4,2))
        self.assertEqual(revised['assignment_count'],results.assignments_list(self.repo,{},limit=0)['total'])

    def test_nonadjacent_evidence_does_not_insert_omitted_text(self):
        f=self.fixture;run=f.run(manual=True);task=self.repo.one('SELECT * FROM tasks ORDER BY input_order');obj=f.response(task);obj['assignments']=[{'code':'EXAMPLE','source_sentence_ids':['S001','S003']}]
        aid=results.accept(self.repo,task['id'],obj,origin='manual',author='test');d=results.detail(self.repo,aid);spans=d['assignments'][0]['sentences'];text=d['task']['full_text'];expected=text[spans[0]['start_character']:spans[0]['end_character']]+'\n'+text[spans[1]['start_character']:spans[1]['end_character']]
        self.assertEqual(d['assignments'][0]['supporting_text'],expected);self.assertNotIn('I asked for help',expected)
    def test_response_recovery_is_idempotent(self):
        f=self.fixture;run=f.run();task=self.repo.one('SELECT * FROM tasks ORDER BY input_order');aid=uid();relative=Path('Runs')/run['run_id']/'Attempts'/aid;folder=self.repo.root/relative;folder.mkdir(parents=True);raw=canonical(f.response(task));atomic(folder/'Final.txt',raw)
        self.repo.insert('attempts',id=aid,run_id=run['run_id'],task_id=task['id'],kind='participant',number=1,session_id=uid(),runtime_relative_path=str(relative),dispatch_at=now(),started_at=now(),state='running');self.repo.db.execute("UPDATE tasks SET status='Running' WHERE id=?",(task['id'],));self.repo.db.commit()
        runner=Runner(self.repo);runner.recover(run['run_id']);first=self.repo.one('SELECT id FROM assessments')['id']
        self.repo.db.execute("UPDATE attempts SET state='running' WHERE id=?",(aid,));self.repo.db.commit();runner.recover(run['run_id'])
        self.assertEqual(self.repo.one('SELECT count(*) n FROM assessments')['n'],1);self.assertEqual(self.repo.one('SELECT id FROM assessments')['id'],first)

    def test_multiple_transcripts_can_share_a_session(self):
        f=self.fixture;original=self.repo.one('SELECT session_id FROM transcripts WHERE id=?',(f.imported['transcript_id'],));f.record['id']=uid();f.record['title']='Second synthetic transcript';f.write()
        second=importing.import_transcript(self.repo,f.request|{'session_id':original['session_id']})
        self.assertNotEqual(second['transcript_id'],f.imported['transcript_id']);self.assertEqual(self.repo.one('SELECT count(*) n FROM sessions')['n'],1)

class RunnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        base=ROOT/'Verification'/'Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.repo=self.f.repo
    async def asyncTearDown(self):self.f.close();self.temp.cleanup()
    async def test_fresh_sessions_pool_and_separate_smoke_usage(self):
        run=self.f.run();active=0;maximum=0;sessions=[]
        async def transport(text,task,key):
            nonlocal active,maximum
            active+=1;maximum=max(maximum,active);await asyncio.sleep(.02)
            if key:obj=json.loads(text.split('\n',1)[1])
            else:obj=self.f.response(task)
            sid=uid();sessions.append(sid);active-=1
            return {'raw':canonical(obj),'session_id':sid,'usage':{'input_tokens':100,'cached_input_tokens':60,'output_tokens':20,'reasoning_output_tokens':10}}
        runner=Runner(self.repo,transport=transport);runner.queue();await runner.pump_task
        saved=self.repo.one('SELECT state FROM runs WHERE id=?',(run['run_id'],));self.assertEqual(saved['state'],'completed');self.assertEqual(maximum,8);self.assertEqual(len(sessions),len(set(sessions)))
        manifest=json.loads((self.repo.root/'Runs'/run['run_id']/'Run Manifest.json').read_text());self.assertEqual(manifest['participant_usage']['input_tokens']['value'],400);self.assertEqual(manifest['smoke_usage']['input_tokens']['value'],800);self.assertEqual(manifest['participant_usage']['cached_share'],.6);self.assertEqual(manifest['status_counts']['Valid'],4)
    async def test_invalid_received_assessment_is_not_retried(self):
        run=self.f.run()
        async def transport(text,task,key):
            await asyncio.sleep(.001)
            return {'raw':canonical(json.loads(text.split('\n',1)[1])) if key else '```json\n{}\n```','session_id':uid()}
        runner=Runner(self.repo,transport=transport);runner.queue();await runner.pump_task
        self.assertEqual(self.repo.one("SELECT count(*) n FROM attempts WHERE kind='participant'")['n'],4);self.assertEqual(self.repo.one("SELECT count(*) n FROM tasks WHERE status='Validation Failed'")['n'],4);self.assertEqual(self.repo.one('SELECT count(*) n FROM assessments')['n'],0)
    async def test_pause_resume_preserves_successes(self):
        run=self.f.run(concurrency=2);started=asyncio.Event()
        async def transport(text,task,key):
            if task:started.set()
            await asyncio.sleep(.05)
            return {'raw':canonical(json.loads(text.split('\n',1)[1]) if key else self.f.response(task)),'session_id':uid()}
        runner=Runner(self.repo,transport=transport);runner.queue();await asyncio.wait_for(started.wait(),5);runner.action(run['run_id'],'pause');await runner.pump_task
        self.assertEqual(self.repo.one('SELECT state FROM runs')['state'],'paused');first={x['task_id'] for x in self.repo.rows("SELECT * FROM attempts WHERE kind='participant'")};self.assertEqual(len(first),2)
        runner.action(run['run_id'],'resume');await runner.pump_task
        self.assertEqual(self.repo.one('SELECT state FROM runs')['state'],'completed')
        for tid in first:self.assertEqual(self.repo.one('SELECT count(*) n FROM attempts WHERE task_id=?',(tid,))['n'],1)

    async def test_transient_failure_retries_fresh_once(self):
        run=self.f.run(concurrency=2);calls={}
        async def transport(text,task,key):
            await asyncio.sleep(.005)
            if key:return {'raw':canonical(json.loads(text.split('\n',1)[1])),'session_id':uid()}
            calls[task['id']]=calls.get(task['id'],0)+1
            return {'raw':None if task['input_order']==1 and calls[task['id']]==1 else canonical(self.f.response(task)),'session_id':uid()}
        runner=Runner(self.repo,transport=transport);runner.queue();await runner.pump_task
        self.assertEqual(self.repo.one('SELECT state FROM runs')['state'],'completed');self.assertEqual(sorted(calls.values()),[1,1,1,2]);self.assertEqual(self.repo.one("SELECT count(*) n FROM attempts WHERE kind='participant'")['n'],5)
