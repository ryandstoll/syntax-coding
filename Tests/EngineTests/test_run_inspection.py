"""Run summary and immutable attempt inspection. No model calls."""
import json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
from common import uid,now,canonical
from test_pipeline import Fixture
import run_inspection,codebooks,importing,results,research

class RunInspectionTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def tasks(self,rid):return run_inspection.detail(self.r,rid)['tasks']
    def attempt(self,rid,task,number=1,state='valid',raw=None,diagnostics=''):
        aid=uid();stamp=now()
        with self.r.transaction():
            self.r.insert('attempts',id=aid,run_id=rid,task_id=task['id'],kind='participant',number=number,session_id=uid(),runtime_relative_path='Runs/'+rid+'/Attempts/'+aid,dispatch_at=stamp,started_at=stamp,finished_at=stamp,state=state,duration_seconds=12,exit_status=0 if state=='valid' else 1,raw_response_asset_id=self.r.asset(raw) if raw is not None else None,diagnostics_asset_id=self.r.asset(diagnostics))
        return aid
    def test_verification_requires_a_matching_assessment_for_every_valid_attempt(self):
        from library_storage import verify
        rid=self.f.run()['run_id']
        task=self.tasks(rid)[0]
        original=self.f.response(task)
        attempt=self.attempt(rid,task,raw=canonical(original))
        with self.assertRaisesRegex(ValueError,'no accepted assessment'):
            verify(self.r.root)
        different=original|{'outcome':'No Applicable Code','assignments':[]}
        results.accept(self.r,task['id'],different,attempt)
        with self.assertRaisesRegex(ValueError,'differs from original response'):
            verify(self.r.root)

    def test_counts_follow_current_assessment_without_double_counting_revision_or_repeated_codes(self):
        rid=self.f.run(manual=True)['run_id']
        for task in self.tasks(rid):results.accept(self.r,task['id'],self.f.response(task),origin='manual',author='Synthetic tester')
        d=run_inspection.detail(self.r,rid)
        self.assertEqual(d['summary'],{'total_assessments':4,'completed':4,'assessments_with_codes':2,'total_assignments':4,'active':0,'pending':0,'failed':0})
        first=d['tasks'][0];self.assertEqual(first['assignment_count'],2)
        obj=self.f.response(first)|{'outcome':'No Applicable Code','assignments':[]}
        revised=results.accept(self.r,first['id'],obj,origin='revision',parent_id=first['assessment_id'],author='Synthetic tester',reason='Synthetic revision')
        after=run_inspection.detail(self.r,rid)
        self.assertEqual(after['summary']['assessments_with_codes'],1);self.assertEqual(after['summary']['total_assignments'],2)
        self.assertEqual(after['tasks'][0]['assessment_id'],revised)
        self.assertEqual(run_inspection.result_location(self.r,rid,revised)['result_index'],0)
        with self.assertRaises(ValueError):run_inspection.result_location(self.r,rid,first['assessment_id'])
    def test_pending_running_failed_and_paused_blocked_states_keep_total_fixed(self):
        rid=self.f.run()['run_id'];tasks=self.tasks(rid)
        for task,status in zip(tasks,['Valid','Running','Request Failed','Validation Failed']):
            if status=='Valid':
                raw=canonical(self.f.response(task));aid=self.attempt(rid,task,raw=raw);results.accept(self.r,task['id'],self.f.response(task),attempt_id=aid)
            else:self.r.db.execute('UPDATE tasks SET status=? WHERE id=?',(status,task['id']))
        self.r.db.commit()
        for state in ['running','paused','blocked','completed_with_failures','cancelled']:
            self.r.db.execute('UPDATE runs SET state=? WHERE id=?',(state,rid));self.r.db.commit()
            s=run_inspection.detail(self.r,rid)['summary']
            self.assertEqual(s['total_assessments'],4);self.assertEqual(s['completed'],1);self.assertEqual(s['active'],1);self.assertEqual(s['failed'],2)
            self.assertEqual(s['completed']+s['active']+s['pending']+s['failed'],4)
            self.assertEqual(s['total_assignments'],2)
    def test_retry_attempts_raw_invalid_response_and_no_response_are_preserved(self):
        rid=self.f.run()['run_id'];task=self.tasks(rid)[0]
        a1=self.attempt(rid,task,1,'request_failed',None,'Connection closed.\n')
        raw='```json\n{"unexpected":"response"}\n```\n';a2=self.attempt(rid,task,2,'validation_failed',raw,'Original diagnostics\n')
        d=run_inspection.detail(self.r,rid);self.assertEqual(d['tasks'][0]['attempt_count'],2);self.assertEqual(d['summary']['total_assignments'],0)
        self.assertIsNone(run_inspection.attempt_detail(self.r,rid,task['id'],a1)['raw_response'])
        result=run_inspection.attempt_detail(self.r,rid,task['id'],a2)
        self.assertEqual(result['raw_response'],raw);self.assertEqual(result['diagnostics'],'Original diagnostics\n')
        with self.assertRaises(ValueError):run_inspection.attempt_detail(self.r,rid,self.tasks(rid)[1]['id'],a2)
        with self.assertRaises(ValueError):run_inspection.attempt_detail(self.r,'other-run',task['id'],a2)
        self.assertEqual(self.r.one('SELECT count(*) n FROM assessments')['n'],0)
    def test_multi_session_multi_dimension_identities_and_canonical_order(self):
        f=self.f;v=codebooks.detail(self.r,f.book['dimension_id'])['versions'][0]
        other=codebooks.save(self.r,{'dimension_key':'EY','name':'Second example','codebook_version':'EY-1','prompt_version':'EY-1-P1','master_prompt':v['master_prompt'].replace('EX','EY'),'codes':[{'key':'EYAMPLE','label':'Second','definition':'Synthetic only.'}]})
        research.permit(self.r,f.project,other['codebook_version_id'])
        second_person=research.save_record(self.r,'people',{'display_name':'Second synthetic participant'})['id']
        f.record['id']=uid();f.record['title']='Second synthetic session';f.write()
        second=importing.import_transcript(self.r,f.request|{'session_title':'Second synthetic session','speakers':{'G':{'role':'guide','person_id':f.guide},'P':{'role':'participant','person_id':second_person}}})
        rid=f.run(manual=True,preparation_ids=[f.imported['preparation_id'],second['preparation_id']],prompt_ids=[f.book['prompt_version_id'],other['prompt_version_id']])['run_id']
        d=run_inspection.detail(self.r,rid);self.assertEqual(d['summary']['total_assessments'],16)
        self.assertEqual(len(set(t['id'] for t in d['tasks'])),16)
        self.assertEqual([t['target_sequence'] for t in d['tasks']],[1]*4+[2]*4+[3]*4+[4]*4)
        self.assertEqual(len({t['participant'] for t in d['tasks']}),2);self.assertEqual(len({t['session_id'] for t in d['tasks']}),2)
        self.assertEqual({t['dimension_key'] for t in d['tasks']},{'EX','EY'})
        self.assertEqual(d['tasks'][0]['block_label'],d['tasks'][4]['block_label'])
    def test_result_navigation_beyond_first_page(self):
        f=self.f;f.record['segments']=[{'id':'SEG'+str(i),'turnID':'TURN'+str(i),'speakerID':'P' if i%2 else 'G','text':'A synthetic response.' if i%2 else 'A synthetic question.','start':i,'end':i+1} for i in range(504)];f.write();f.imported=importing.import_transcript(self.r,f.request)
        rid=f.run(manual=True)['run_id'];tasks=self.tasks(rid);self.assertEqual(len(tasks),252)
        for task in tasks:results.accept(self.r,task['id'],f.response(task)|{'outcome':'No Applicable Code','assignments':[]},origin='manual',author='Synthetic tester')
        last=self.tasks(rid)[-1]['assessment_id'];location=run_inspection.result_location(self.r,rid,last)
        self.assertEqual(location['page'],1);self.assertEqual(location['result_index'],251)
        self.assertIn(last,[row['id'] for row in results.listing(self.r,{'run_id':rid},offset=250)['rows']])
    def test_inspection_does_not_mutate_records(self):
        rid=self.f.run()['run_id'];task=self.tasks(rid)[0];aid=self.attempt(rid,task,raw='{}')
        before=self.r.db.total_changes
        run_inspection.detail(self.r,rid);run_inspection.attempt_detail(self.r,rid,task['id'],aid)
        self.assertEqual(self.r.db.total_changes,before)
        with self.assertRaises(ValueError):run_inspection.detail(self.r,'unknown')

if __name__=='__main__':unittest.main()
