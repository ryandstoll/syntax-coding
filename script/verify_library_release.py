"""Deterministic longitudinal storage acceptance fixture; no model or API calls."""
import sys, json, time, copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from common import uid, canonical, atomic
from test_pipeline import Fixture
from repository import Repository
import research, importing, codebooks, planning, results, library_storage as storage

base=ROOT/'Verification'/('Library Scale-'+uid()[:8]);base.mkdir()
clock=time.monotonic();f=Fixture(base);r=f.repo
people=[f.person,research.save_record(r,'people',{'display_name':'Second synthetic participant'})['id']]
preps=[f.imported['preparation_id']]
for pi,person in enumerate(people):
    for session in range(16):
        if pi==0 and session==0:continue
        f.record['id']=uid();f.record['title']=f'Synthetic person {pi+1}, session {session+1}'
        f.record['segments'][1]['text']=f'Synthetic session {session+1}.  I asked for help.\nI tried again.';f.write()
        request=copy.deepcopy(f.request);request['session_title']=f.record['title'];request['session_number']=str(session+1);request['speakers']['P']['person_id']=person
        imported=importing.import_transcript(r,request);preps.append(imported['preparation_id'])
prompts=[f.book['prompt_version_id']]
master=r.read_asset(r.one('SELECT master_prompt_asset_id FROM prompt_versions WHERE id=?',(prompts[0],))['master_prompt_asset_id']).decode()
for i in range(2,9):
    key='D'+str(i);version=key+'-1';pv=version+'-P1'
    text=master.replace('EX-1-P1',pv).replace('Dimension ID: EX','Dimension ID: '+key).replace('Codebook version: EX-1','Codebook version: '+version)
    saved=codebooks.save(r,{'dimension_key':key,'name':'Synthetic dimension '+str(i),'codebook_version':version,'prompt_version':pv,'master_prompt':text,'codes':[{'key':'EXAMPLE','definition':'Synthetic evidence fixture.'}],'ordering':'source-code-remainder'})
    research.permit(r,f.project,saved['codebook_version_id']);prompts.append(saved['prompt_version_id'])
run=planning.freeze(r,{'project_id':f.project,'preparation_ids':preps,'prompt_ids':prompts,'manual':True,'concurrency':16})
for t in r.rows('SELECT * FROM tasks'):
    d=planning.task_data(r,t['id']);obj=d['expected']|{'outcome':'Codes Assigned','assignments':[{'code':'EXAMPLE','source_sentence_ids':['S001']},{'code':'EXAMPLE','source_sentence_ids':['S003']}]}
    results.accept(r,t['id'],obj,origin='manual',author='Synthetic scale fixture')
r.db.execute("UPDATE runs SET state='completed' WHERE id=?",(run['run_id'],));r.db.commit();results.select_first(r,run['run_id'])
assert len(preps)==32 and len(prompts)==8
assert r.one('SELECT count(*) n FROM assessments')['n']==1024
original=storage.fingerprint(r);setup=time.monotonic()-clock
start=time.monotonic();backup=storage.backup(r);backup_seconds=time.monotonic()-start
start=time.monotonic();restored=storage.restore(backup['path'],base/'Recovered.syntaxlibrary');restore_seconds=time.monotonic()-start
recovered=Repository(restored['path'])
try:
    assert storage.fingerprint(recovered)==original
    counts=results.descriptives(recovered,{'run_id':run['run_id']})
    assert counts['assessment_count']==1024 and counts['assignment_count']==2048
    verified=storage.verify(recovered.root)
finally:recovered.close();f.close()
report={'participants':2,'sessions_per_participant':16,'dimensions':8,'assessments':1024,'assignments':2048,'setup_seconds':setup,'backup_seconds':backup_seconds,'restore_seconds':restore_seconds,'total_seconds':time.monotonic()-clock,'verified':verified,'logical_data_and_run_artifacts_identical':True,'library_path':str(base),'model_calls':0,'api_calls':0}
atomic(ROOT/'Verification/Library Scale Verification.json',json.dumps(report,indent=2));print(json.dumps(report,indent=2))
