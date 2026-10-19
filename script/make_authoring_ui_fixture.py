"""Release 3 native QA uses only synthetic records and deterministic transport."""
import asyncio,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from common import uid,canonical,atomic
from execution import Runner
import codebooks,codebook_drafts,configurations,planning,results
folder=ROOT/'Verification'/('Authoring UI '+uid()[:8]);f=Fixture(folder);r=f.repo
baseline=f.run(manual=True,name='Baseline synthetic coding')
for task in r.rows('SELECT * FROM tasks'):results.accept(r,task['id'],f.response(task),origin='manual',author='Synthetic fixture')
results.select_first(r,baseline['run_id']);r.db.execute("UPDATE runs SET state='completed' WHERE id=?",(baseline['run_id'],));r.db.commit()
settings={'prompt_ids':[f.book['prompt_version_id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':16,'preceding':1,'following':0}
config=configurations.save(r,settings|{'name':'Synthetic standard setup'})
configurations.save(r,settings|{'name':'Synthetic standard setup','preset_id':config['preset_id'],'base_version_id':config['id'],'concurrency':32})
codebook_drafts.save(r,{'request':{'editor_mode':'new','name':'Synthetic unfinished dimension','dimension_key':'DRAFT','codebook_version':'1.0','prompt_version':'1.0-P1','codes':[],'master_prompt':'Unfinished prompt — exact draft text.','preceding':1,'following':0}})
exp=planning.experiments(r,{'name':'Synthetic reasoning comparison','purpose':'Native release verification only. No model requests.','project_id':f.project,'preparation_ids':[f.imported['preparation_id']],'conditions':[settings|{'name':'High reasoning'},settings|{'name':'Low reasoning','reasoning':'low'}],'repetitions':2})
async def execute():
    async def transport(text,task,key):
        obj=json.loads(text.split('\n',1)[1]) if key else f.response(task)
        return {'raw':canonical(obj),'session_id':uid(),'usage':{'input_tokens':15000,'cached_input_tokens':10000,'output_tokens':300,'reasoning_output_tokens':200}}
    runner=Runner(r,transport=transport);runner.queue();await runner.pump_task
asyncio.run(execute());atomic(ROOT/'Verification/Release 3 UI Fixture.json',canonical({'library':str(r.root),'experiment_id':exp['experiment_id'],'participant_model_calls':0}));print(r.root);f.close()
