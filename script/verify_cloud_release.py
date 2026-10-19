"""Synthetic longitudinal migration, sync, backup, evidence and export acceptance."""
import sys,json,time,sqlite3,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from common import uid,canonical,digest,atomic
from repository import Repository
from test_pipeline import Fixture
import research,importing,codebooks,planning,results,exporting,library_sync as sync,library_storage as storage

base=ROOT/'Verification'/('Cloud Scale-'+uid()[:8]);base.mkdir();start=time.monotonic();f=Fixture(base/'Source');r=f.repo
people=[f.person,research.save_record(r,'people',{'display_name':'Second synthetic participant'})['id']];preps=[f.imported['preparation_id']]
for pi,person in enumerate(people):
 for session in range(16):
  if pi==0 and session==0:continue
  f.record['id']=uid();f.record['title']=f'Synthetic person {pi+1}, session {session+1}';f.write()
  request=dict(f.request,session_title=f.record['title'],speakers={'G':{'role':'guide','person_id':f.guide},'P':{'role':'participant','person_id':person}})
  preps.append(importing.import_transcript(r,request)['preparation_id'])
prompts=[f.book['prompt_version_id']];master=r.read_asset(r.one('SELECT master_prompt_asset_id FROM prompt_versions')['master_prompt_asset_id']).decode()
for i in range(2,9):
 key='D'+str(i);text=master.replace('EX-1-P1',key+'-1-P1').replace('Dimension ID: EX','Dimension ID: '+key).replace('Codebook version: EX-1','Codebook version: '+key+'-1')
 book=codebooks.save(r,{'dimension_key':key,'name':'Synthetic dimension '+str(i),'codebook_version':key+'-1','prompt_version':key+'-1-P1','master_prompt':text,'codes':[{'key':'EXAMPLE','definition':'Synthetic evidence fixture.'}],'ordering':'source-code-remainder'})
 research.permit(r,f.project,book['codebook_version_id']);prompts.append(book['prompt_version_id'])
rid=planning.freeze(r,{'project_id':f.project,'preparation_ids':preps,'prompt_ids':prompts,'manual':True,'concurrency':16})['run_id']
for t in r.rows('SELECT * FROM tasks'):
 d=planning.task_data(r,t['id']);obj=d['expected']|{'outcome':'Codes Assigned','assignments':[{'code':'EXAMPLE','source_sentence_ids':['S001']},{'code':'EXAMPLE','source_sentence_ids':['S003']}]}
 results.accept(r,t['id'],obj,origin='manual',author='Synthetic scale fixture')
r.db.execute("UPDATE runs SET state='completed' WHERE id=?",(rid,));r.db.commit();results.select_first(r,rid)
# Exercise the actual additive migration from a completed schema-3 data set.
old_tables={x['name']:r.rows('SELECT * FROM "'+x['name']+'"') for x in r.rows("SELECT name FROM sqlite_master WHERE type='table'") if not x['name'].startswith('sync_') and x['name'] not in {'run_ownership','library'}}
for person in old_tables['people']:person.pop('role',None)
files={str(p.relative_to(r.root)):digest(p.read_bytes()) for p in storage.content_files(r.root)};root=r.root;r.close()
db=sqlite3.connect(root/'Research.sqlite')
for t in ['sync_record_heads','sync_versions','sync_conflicts','sync_packets','sync_heads','sync_baseline','sync_state','sync_event_ids','run_ownership']:db.execute('DROP TABLE '+t)
db.execute('ALTER TABLE people DROP COLUMN role');db.execute('UPDATE library SET schema_version=3');db.commit();db.close();r=Repository(root);f.repo=r
assert all(r.rows('SELECT '+','.join(rows[0])+' FROM "'+t+'"')==rows for t,rows in old_tables.items() if rows)
assert all(digest((root/p).read_bytes())==h for p,h in files.items())
migration=storage.history(r);assert any('Before-cloud-schema-4-' in b['path'] for b in migration)
migration_seconds=time.monotonic()-start
clock=time.monotonic();sync.enable(r);other=Repository(base/'Replica.syntaxlibrary');sync.enable(other,sync.status(r)['workspace'])
for packet in sync.pending(r)['packets']:
 for blob in packet['blobs']:atomic(sync.directory(other)/'Blobs'/blob['id'],Path(blob['path']).read_bytes())
 incoming=sync.directory(other)/('Incoming-'+packet['id']+'.json');atomic(incoming,Path(packet['path']).read_bytes());sync.receive(other,incoming)
sync_seconds=time.monotonic()-clock;verified=storage.verify(other.root);counts=results.descriptives(other,{'run_id':rid});assert counts['assessment_count']==1024 and counts['assignment_count']==2048
for table in ['people','sessions','transcripts','blocks','sentences','assessments','assignments','assignment_sentences']:
 assert sorted(map(canonical,r.rows('SELECT * FROM '+table)))==sorted(map(canonical,other.rows('SELECT * FROM '+table)))
clock=time.monotonic();backup=other.backup();restored=storage.restore(backup['path'],base/'Recovered.syntaxlibrary');storage.verify(restored['path']);backup_seconds=time.monotonic()-clock
clock=time.monotonic();out=exporting.export(other,{'destination':str(base/'Export'),'filters':{'run_id':rid}});assert out['assessments']==1024 and out['assignments']==2048
contract,tables=exporting.collect(other,{'run_id':rid});assert contract['version']=='1.4';assert tables['Runs'][0]['owner_device_id']==r.device['id'];export_seconds=time.monotonic()-clock
report={'status':'PASS','participants':2,'sessions_per_participant':16,'dimensions':8,'assessments':1024,'assignments':2048,'old_schema_3_tables_and_files_preserved':True,'migration_fixture_setup_seconds':migration_seconds,'replication_seconds':sync_seconds,'backup_restore_seconds':backup_seconds,'export_seconds':export_seconds,'total_seconds':time.monotonic()-start,'replica_integrity':verified,'export_contract':contract['version'],'export_tables':len(tables),'model_calls':0,'cloud_calls':0,'fixture':str(base),'legacy_historical_verifier':'verify_research_update.py compares against the initial development-library baseline and is not the release-4 preservation test.'}
atomic(ROOT/'Verification/Cloud Scale Verification.json',json.dumps(report,indent=2));print(json.dumps(report,indent=2));other.close();f.close()
