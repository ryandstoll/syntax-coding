"""Release 3 persistence, isolation, pairing and export acceptance tests. No models."""
import asyncio,json,sqlite3,tempfile,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import canonical,digest
import configurations,codebook_drafts,codebooks,planning,experiments,results,exporting,library_storage
from repository import Repository
from execution import Runner

class AuthoringTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def settings(self,**changes):return {'prompt_ids':[self.f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':16,'preceding':1,'following':0}|changes
    def design(self,**changes):return {'name':'Synthetic comparison','project_id':self.f.project,'preparation_ids':[self.f.imported['preparation_id']],'conditions':[self.settings(name='High'),self.settings(name='Low',reasoning='low')],'repetitions':2}|changes
    def test_reusable_versions_do_not_change_frozen_run(self):
        first=configurations.save(self.r,self.settings(name='Reusable'))
        old=self.f.run(**self.settings(),based_on_preset_version_id=first['id']);before=self.r.one('SELECT * FROM runs WHERE id=?',(old['run_id'],))
        second=configurations.save(self.r,self.settings(name='Reusable',preset_id=first['preset_id'],base_version_id=first['id'],reasoning='low',concurrency=32))
        self.assertEqual(second['version'],2);self.assertEqual(configurations.resolve(self.r,first['id'])['concurrency'],16)
        self.assertEqual(self.r.one('SELECT * FROM runs WHERE id=?',(old['run_id'],)),before)
        with self.assertRaisesRegex(ValueError,'newer version'):configurations.save(self.r,self.settings(name='Reusable',preset_id=first['preset_id'],base_version_id=first['id']))
        with self.assertRaises(sqlite3.IntegrityError):self.r.db.execute("UPDATE configuration_preset_versions SET settings_json='{}'")
        self.r.db.rollback();configurations.archive(self.r,first['preset_id'])
        self.assertEqual(configurations.listing(self.r),[])
        with self.assertRaisesRegex(ValueError,'active configuration'):configurations.resolve(self.r,second['id'])
        configurations.archive(self.r,first['preset_id'],False);self.assertEqual(len(configurations.listing(self.r)),2)
    def test_invalid_presets_do_not_create_records(self):
        for invalid in [self.settings(concurrency=0),self.settings(concurrency=True),self.settings(preceding=5),self.settings(prompt_ids=[]),self.settings(reasoning='')]:
            with self.assertRaises(ValueError):configurations.save(self.r,invalid|{'name':'Invalid'})
        self.assertEqual(self.r.one('SELECT count(*) n FROM configuration_presets')['n'],0)
    def test_draft_incomplete_roundtrip_conflict_and_discard(self):
        request={'dimension_key':'NEW','name':'Work in progress','master_prompt':' exact\r\n🧭  ','codes':[],'preceding':''}
        saved=codebook_drafts.save(self.r,{'request':request});row=self.r.one('SELECT * FROM codebook_drafts WHERE id=?',(saved['id'],))
        self.assertEqual(json.loads(row['request_json']),request)
        self.assertFalse(self.r.one("SELECT id FROM dimensions WHERE dimension_key='NEW'"))
        changed=codebook_drafts.save(self.r,saved|{'request':request|{'name':'New title'}})
        with self.assertRaisesRegex(ValueError,'another editor'):codebook_drafts.save(self.r,saved|{'request':request})
        with self.assertRaises(ValueError):codebook_drafts.publish(self.r,changed)
        self.assertTrue(self.r.one('SELECT id FROM codebook_drafts WHERE id=?',(saved['id'],)))
        codebook_drafts.remove(self.r,changed);self.assertEqual(self.r.rows('SELECT * FROM codebook_drafts'),[])
    def test_draft_publication_atomic_and_exact(self):
        old=codebooks.detail(self.r,self.f.book['dimension_id'])['versions'][0]
        request={'dimension_id':self.f.book['dimension_id'],'editor_mode':'version','dimension_key':'EX','name':'Example dimension','codebook_version':'EX-2','prompt_version':'EX-2-P1','master_prompt':old['master_prompt'].replace('EX-1','EX-2'),'codes':[{'key':'EXAMPLE','label':'Example','definition':'New definition.'}],'ordering':'source-code-remainder'}
        saved=codebook_drafts.save(self.r,{'request':request});published=codebook_drafts.publish(self.r,saved)
        self.assertEqual(published['dimension_id'],self.f.book['dimension_id']);self.assertEqual(self.r.rows('SELECT * FROM codebook_drafts'),[])
        current=codebooks.detail(self.r,self.f.book['dimension_id']);self.assertEqual(len(current['versions']),2)
        self.assertEqual(next(v for v in current['versions'] if v['id']==published['prompt_version_id'])['master_prompt'],request['master_prompt'])
        self.assertEqual(next(v for v in current['versions'] if v['id']==old['id']),old)
    def test_v2_migration_preserves_ids_and_backup(self):
        root=self.r.root;old={t:self.r.rows('SELECT * FROM '+t) for t in ['dimensions','codebook_versions','prompt_versions','blocks','sentences']};self.r.close()
        db=sqlite3.connect(root/'Research.sqlite')
        for table in ['codebook_drafts','experiment_condition_configurations','configuration_preset_versions','configuration_presets']:db.execute('DROP TABLE '+table)
        db.execute('ALTER TABLE people DROP COLUMN role');db.execute('UPDATE library SET schema_version=2');db.commit();db.close()
        self.r=Repository(root);self.f.repo=self.r
        self.assertEqual(self.r.one('SELECT schema_version FROM library')['schema_version'],5)
        for table,rows in old.items():self.assertEqual(self.r.rows('SELECT * FROM '+table),rows)
        backups=list((root/'Backups').glob('Before-authoring-schema-3-*'));self.assertEqual(len(backups),1);self.assertTrue(library_storage.verify(backups[0],True)['ok'])
    def test_failed_condition_rolls_back_whole_experiment(self):
        from unittest.mock import patch
        original=planning.freeze;count=0;before=set((self.r.root/'Runs').iterdir())
        def fail(*args,**kwargs):
            nonlocal count;count+=1
            if count==2:raise ValueError('Synthetic late freeze failure')
            return original(*args,**kwargs)
        with patch.object(planning,'freeze',side_effect=fail):
            with self.assertRaisesRegex(ValueError,'late freeze'):planning.experiments(self.r,self.design())
        for table in ['experiments','experiment_conditions','runs','run_targets','tasks','configurations']:self.assertEqual(self.r.one('SELECT count(*) n FROM '+table)['n'],0)
        self.assertEqual(set((self.r.root/'Runs').iterdir()),before)
    def test_mixed_dimensions_and_bad_repetitions_rejected_before_freeze(self):
        for request in [self.design(repetitions=True),self.design(conditions=[self.settings(name='Same'),self.settings(name=' same ')]),self.design(conditions=[self.settings(name='Valid'),self.settings(name='Invalid',preceding=5)])]:
            with self.assertRaises(ValueError):planning.experiments(self.r,request)
        self.assertEqual(self.r.rows('SELECT * FROM experiments'),[])
    def test_multidimension_experiment_independence_and_exports(self):
        from research import permit
        old=codebooks.detail(self.r,self.f.book['dimension_id'])['versions'][0]
        book=codebooks.save(self.r,{'dimension_key':'EY','name':'Second','codebook_version':'EY-1','prompt_version':'EY-1-P1','master_prompt':old['master_prompt'].replace('EX','EY'),'codes':[{'key':'EYAMPLE','definition':'Synthetic second dimension.'}],'ordering':'source-code-remainder'})
        permit(self.r,self.f.project,book['codebook_version_id']);prompts=[self.f.book['prompt_version_id'],book['prompt_version_id']]
        design=self.design(conditions=[self.settings(name='High',prompt_ids=prompts),self.settings(name='Low',prompt_ids=prompts,reasoning='low')])
        exp=planning.experiments(self.r,design);self.assertEqual(len(exp['run_ids']),4)
        self.assertEqual(self.r.one('SELECT count(*) n FROM experiment_condition_configurations')['n'],4)
        plans=[json.loads(self.r.read_asset(r['manifest_asset_id'])) for r in self.r.rows('SELECT * FROM runs')]
        self.assertTrue(all(len(p['targets'])==2 for p in plans))
        self.assertEqual(self.r.one('SELECT count(*) n FROM tasks')['n'],32)
        self.assertEqual(self.r.rows('SELECT * FROM result_selections'),[])
        data=experiments.detail(self.r,exp['experiment_id']);self.assertEqual(len(data['comparisons']),2);self.assertEqual(data['comparisons'][0]['matched_assessments'],0)
        # Accept explicit deterministic outputs; never invoke or reinterpret a model.
        for run in self.r.rows('SELECT * FROM runs'):
            for t in self.r.rows('SELECT t.* FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=?',(run['id'],)):
                d=planning.task_data(self.r,t['id']);results.accept(self.r,t['id'],d['expected']|{'outcome':'No Applicable Code','assignments':[]},origin='manual',author='Synthetic fixture')
        data=experiments.detail(self.r,exp['experiment_id']);self.assertTrue(all(p['matched_assessments']==8 and p['exact_evidence_matches']==8 for p in data['comparisons']))
        self.assertTrue(all(r['input_tokens'] is None for r in data['runs']))
        target=Path(self.temp.name)/'Experiment export';experiments.export(self.r,{'id':exp['experiment_id'],'destination':str(target)})
        self.assertEqual(len(list(target.glob('*/Results.xlsx'))),4);self.assertTrue((target/'Paired Agreement.jsonl').exists());self.assertEqual(self.r.rows('SELECT * FROM result_selections'),[])
        package=json.loads(next(target.glob('*/Data Dictionary.json')).read_text());self.assertEqual(package['version'],'1.4')
    def test_saved_configuration_export_provenance(self):
        saved=configurations.save(self.r,self.settings(name='Reusable'));run=self.f.run(**self.settings(),based_on_preset_version_id=saved['id'])
        _,tables=exporting.collect(self.r,{'run_id':run['run_id']})
        self.assertEqual(tables['ConfigurationPresetVersions'][0]['preset_version_id'],saved['id'])
        self.assertEqual(tables['ConfigurationPresets'][0]['preset_id'],saved['preset_id'])

class ExperimentExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_condition_repetitions_use_independent_sessions_and_preserve_selected_results(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as temp:
            f=Fixture(temp);r=f.repo
            try:
                baseline=f.run(manual=True)
                for task in r.rows('SELECT * FROM tasks'):results.accept(r,task['id'],f.response(task),origin='manual',author='Fixture')
                results.select_first(r,baseline['run_id']);selection=r.rows('SELECT * FROM result_selections');ids=[]
                base_setup={'prompt_ids':[f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':16,'preceding':1,'following':0}
                exp=planning.experiments(r,{'name':'Independent conditions','project_id':f.project,'preparation_ids':[f.imported['preparation_id']],'conditions':[base_setup|{'name':'High'},base_setup|{'name':'Low','reasoning':'low'}],'repetitions':2})
                async def transport(text,task,key):
                    await asyncio.sleep(.002)
                    obj=json.loads(text.split('\n',1)[1]) if key else f.response(task)
                    session=__import__('common').uid();ids.append(session)
                    return {'raw':canonical(obj),'session_id':session,'usage':{'input_tokens':100,'cached_input_tokens':60,'output_tokens':20,'reasoning_output_tokens':10}}
                runner=Runner(r,transport=transport);runner.queue();await runner.pump_task
                self.assertEqual(r.rows('SELECT * FROM result_selections'),selection)
                self.assertEqual(len(ids),len(set(ids)));self.assertTrue(all(x['state']=='completed' for x in r.rows("SELECT * FROM runs WHERE kind='experiment'")))
                data=experiments.detail(r,exp['experiment_id'])
                self.assertTrue(all(x['matched_assessments']==4 and x['exact_evidence_matches']==4 for x in data['comparisons']))
                self.assertTrue(all(x['input_tokens']==400 and x['cached_input_tokens']==240 and x['output_tokens']==80 and x['reasoning_tokens']==40 for x in data['runs']))
                self.assertTrue(library_storage.verify(r.root)['ok'])
            finally:f.close()
