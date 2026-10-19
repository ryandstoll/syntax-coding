"""Live import→prepare→code→export check using one explicitly synthetic focal response.
Uses the exact starter LOC prompt, gpt-6.1-sol/high and concurrency 8.
Never imports research files; ChatGPT sign-in only, no API keys.
"""
import asyncio,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from server import Application
from common import now,uid,canonical,atomic,require
import research,importing,planning,exporting
async def main():
    out=ROOT/'Verification'/('Live Pipeline '+now().replace(':','-'));app=Application(out/'Workspace.syntaxlibrary',ROOT/'Resources');r=app.repo
    project=research.save_record(r,'projects',{'name':'Synthetic live pipeline verification','project_code':'SYN-LIVE'})['id']
    participant=research.save_record(r,'people',{'display_name':'Synthetic participant'})['id'];guide=research.save_record(r,'people',{'display_name':'Synthetic guide'})['id']
    source=out/'Synthetic Transcript.verbatim';source.mkdir(parents=True)
    doc={'schemaVersion':1,'id':uid(),'title':'Synthetic execution fixture','speakers':[{'id':'G','name':'Guide','role':'Interviewer'},{'id':'P','name':'Participant','role':'Participant'}],'segments':[{'id':'G1','turnID':'GT','speakerID':'G','start':0,'end':5,'text':'What could you influence in that situation?'},{'id':'P1','turnID':'PT','speakerID':'P','start':6,'end':20,'text':'I chose to ask for feedback. The deadline was fixed, but I could change how I prepared.'}],'metadata':{'synthetic_fixture':'true'}}
    atomic(source/'Project.json',canonical(doc));imported=importing.import_transcript(r,{'path':str(source),'project_id':project,'confirmed_content':True,'speakers':{'P':{'role':'participant','person_id':participant},'G':{'role':'guide','person_id':guide}}})
    prompt=r.one('SELECT pv.id,cb.id codebook_id FROM prompt_versions pv JOIN codebook_versions cb ON cb.id=pv.codebook_version_id JOIN dimensions d ON d.id=cb.dimension_id WHERE d.dimension_key=\'LOC\'')
    research.permit(r,project,prompt['codebook_id'])
    run=planning.freeze(r,{'name':'Synthetic live end-to-end','project_id':project,'preparation_ids':[imported['preparation_id']],'prompt_ids':[prompt['id']],'model':'gpt-6.1-sol','reasoning':'high','concurrency':8})
    app.runner.queue();await app.runner.pump_task
    saved=r.one('SELECT * FROM runs WHERE id=?',(run['run_id'],));require(saved['state']=='completed','Synthetic live pipeline did not complete; preserved run logs show the failure.')
    exported=exporting.export(r,{'destination':str(out/'Data Package'),'filters':{'run_id':run['run_id']}})
    require(exported['assessments']==1,'Expected one validated synthetic assessment in the export.')
    manifest=json.loads((r.root/'Runs'/run['run_id']/'Run Manifest.json').read_text())
    report={'application':'Syntax','verification':'Synthetic live import/prepare/code/export','no_real_participant_content':True,'model':'gpt-6.1-sol','reasoning':'high','configured_concurrency':8,'synthetic_focal_requests':1,'smoke_tests':8,'assessment_count':exported['assessments'],'assignment_count':exported['assignments'],'run_directory':str(r.root/'Runs'/run['run_id']),'export_directory':exported['path'],'measurements':manifest}
    atomic(out/'Verification.json',json.dumps(report,indent=2)+'\n');r.close();print(json.dumps({'status':'passed','path':str(out),'assignments':exported['assignments']}))
asyncio.run(main())
