#!/usr/bin/env python3
"""Eight independent, content-free smoke tests via the installed official Codex CLI.
No transcript is imported, no participant task is created, and no API key is used.
"""
import asyncio,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from repository import Repository
from account import account,executable
from execution import Runner,OVERRIDES
from codebooks import output_schema
from common import now,uid,digest,canonical,atomic,require
async def main():
    started=now();stamp=started.replace(':','-');out=ROOT/'Verification'/('Live Smoke '+stamp);repo=Repository(out/'Workspace.syntaxlibrary');cli=executable()
    info=await account(cli);require(info['connected'],'ChatGPT sign-in required.')
    model=next((m for m in info['models'] if m['id']=='gpt-6.1-sol'),None);require(model and 'high' in model['reasoning'],'Exact requested model/reasoning is unavailable.')
    proc=await asyncio.create_subprocess_exec(cli,'--version',stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE);stdout,_=await proc.communicate()
    project=uid();repo.insert('projects',id=project,project_code='SMOKE',name='Synthetic connection verification only',created_at=started,updated_at=started)
    runid=uid();plan={'model':'gpt-6.1-sol','reasoning':'high','concurrency':8,'timeout_seconds':1800,'security_profile':OVERRIDES,'cli':{'path':cli,'version':stdout.decode().strip(),'sha256':digest(Path(cli).read_bytes())},'cache_strategy':'automatic-stable-context'}
    repo.insert('runs',id=runid,project_id=project,name='Synthetic connection verification only',kind='coding',concurrency=8,configuration_snapshot_json=canonical(plan),state='preflight',created_at=started);repo.db.commit()
    run=repo.one('SELECT * FROM runs WHERE id=?',(runid,));runner=Runner(repo);schema=canonical(output_schema('SYNTHETIC','SYNTHETIC-1',['EXAMPLE']));jobs=[];clock=time.monotonic()
    for i in range(8):
        key='SMOKE_'+uid();obj={'transcript_id':key,'focal_block_id':'B_SYNTHETIC','dimension_id':'SYNTHETIC','codebook_version':'SYNTHETIC-1','outcome':'No Applicable Code','assignments':[]}
        jobs.append(runner.invocation(run,smoke_key=key,schema=schema,smoke_text='Synthetic connection test. No participant content. Return exactly this JSON object, with no other text:\n'+canonical(obj)))
    results=await asyncio.gather(*jobs);elapsed=time.monotonic()-clock;passed=sum(r['state']=='valid' for r in results)
    repo.db.execute('UPDATE runs SET state=?,finished_at=? WHERE id=?',('completed' if passed==8 else 'blocked',now(),runid));repo.db.commit();runner.progress(runid)
    report={'started_at':started,'finished_at':now(),'model':'gpt-6.1-sol','reasoning':'high','configured_concurrency':8,'valid':passed,'failed':8-passed,'wall_seconds':elapsed,'participant_requests':0,'api_calls':0,'cost':None,'run_directory':str(repo.root/'Runs'/runid),'results':results}
    atomic(out/'Verification.json',json.dumps(report,indent=2)+'\n');repo.close();print(json.dumps(report))
    if passed!=8:raise SystemExit(1)
asyncio.run(main())
