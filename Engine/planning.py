"""Freeze complete requests, schemas, settings and canonical task order before dispatch."""
from pathlib import Path
import json,shutil
from common import now,uid,digest,canonical,atomic,require
from importing import input_text
from coding_contract import LEGACY,CURRENT,schema_contract,require_current,working_directory
ROOT=Path(__file__).resolve().parent

def task_data(repo,task_id):
    t=repo.one('''SELECT t.*,rt.run_id,rt.codebook_version_id,rt.configuration_id,b.block_label,b.full_text,p.source_transcript_id,d.dimension_key,cb.version codebook_version,pv.assignment_order_json,pv.schema_json
    FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id JOIN blocks b ON b.id=t.block_id JOIN preparations p ON p.id=rt.preparation_id JOIN dimensions d ON d.id=rt.dimension_id JOIN codebook_versions cb ON cb.id=rt.codebook_version_id LEFT JOIN configurations c ON c.id=rt.configuration_id LEFT JOIN prompt_versions pv ON pv.id=c.prompt_version_id WHERE t.id=?''',(task_id,))
    require(t,'Unknown coding task.');t['sentences']=repo.rows('SELECT * FROM sentences WHERE block_id=? ORDER BY sequence',(t['block_id'],));t['codes']=repo.rows('SELECT * FROM codes WHERE codebook_version_id=? ORDER BY sequence',(t['codebook_version_id'],))
    t['coding_contract']=schema_contract(t['schema_json']) if t['schema_json'] else LEGACY
    t['expected']={'dimension_id':t['dimension_key'],'codebook_version':t['codebook_version']}
    if t['coding_contract']==LEGACY:t['expected']={'transcript_id':t['source_transcript_id'],'focal_block_id':t['block_label']}|t['expected']
    return t

def legacy_context_input(repo,preparation,block,before,after):
    pi=repo.one('SELECT * FROM prepared_inputs WHERE preparation_id=? AND block_id=?',(preparation['id'],block['id']))
    context=repo.rows('SELECT b.*,s.label speaker_label,s.role FROM blocks b JOIN speakers s ON s.id=b.speaker_id WHERE preparation_id=? AND sequence BETWEEN ? AND ? AND b.id<>? ORDER BY sequence',(preparation['id'],max(1,block['sequence']-before),block['sequence']+after,block['id']))
    if before==1 and after==0 and pi:return repo.read_asset(pi['input_asset_id']).decode('utf-8'),context
    sentences=repo.rows('SELECT * FROM sentences WHERE block_id=? ORDER BY sequence',(block['id'],))
    def wire(b):return f"Block ID: {b['block_label']}\nSpeaker ID: {b['speaker_id']}\nRole: {b['role']}\nFull text:\n{b['full_text']}"
    focal=''.join('['+s['sentence_label']+'] '+s['full_text'] for s in sentences)
    prior='\n\n'.join(wire(b) for b in context if b['sequence']<block['sequence']) or 'NONE';following='\n\n'.join(wire(b) for b in context if b['sequence']>block['sequence']) or 'NONE'
    return f"<input>\ntranscript_id: {preparation['source_transcript_id']}\nfocal_block_id: {block['block_label']}\n<preceding_blocks>\n{prior}\n</preceding_blocks>\n<focal_block>\nBlock ID: {block['block_label']}\nRole: Participant\nFull text with supplied sentence IDs:\n{focal}\n</focal_block>\n<following_blocks>\n{following}\n</following_blocks>\n</input>\n",context

def context_input(repo,preparation,block,before,after):
    context=repo.rows('SELECT b.*,s.role FROM blocks b JOIN speakers s ON s.id=b.speaker_id WHERE preparation_id=? AND sequence BETWEEN ? AND ? AND b.id<>? ORDER BY sequence',(preparation['id'],max(1,block['sequence']-before),block['sequence']+after,block['id']))
    sentences=repo.rows('SELECT * FROM sentences WHERE block_id=? ORDER BY sequence',(block['id'],))
    # Equality within this request can clarify turns, without exposing stored speaker IDs/names.
    speakers={}
    for item in sorted(context+[block],key=lambda b:b['sequence']):
        if item['speaker_id'] not in speakers:speakers[item['speaker_id']]='Speaker '+str(len(speakers)+1)
    roles={'participant':'Participant','guide':'Guide','other':'Other','unassigned':'Unassigned'}
    def wire(b,focal=False):
        text=''.join('['+s['sentence_label']+'] '+s['full_text'] for s in sentences) if focal else b['full_text']
        return 'Speaker: '+speakers[b['speaker_id']]+'\nRole: '+roles.get(b['role'],'Other')+'\n'+('Full text with supplied sentence IDs:' if focal else 'Full text:')+'\n'+text
    prior='\n\n'.join(wire(b) for b in context if b['sequence']<block['sequence']) or 'NONE'
    following='\n\n'.join(wire(b) for b in context if b['sequence']>block['sequence']) or 'NONE'
    return '<input>\n<preceding_blocks>\n'+prior+'\n</preceding_blocks>\n<focal_block>\n'+wire(block,True)+'\n</focal_block>\n<following_blocks>\n'+following+'\n</following_blocks>\n</input>\n',context

def freeze(repo,request,kind='coding',condition=None,repetition=1):
    project=request['project_id'];preps=request['preparation_ids'];prompts=request.get('prompt_ids',[]);manual=bool(request.get('manual'))
    require(repo.one('SELECT id FROM projects WHERE id=?',(project,)),'Select a project.')
    require(preps and len(preps)==len(set(preps)),'Select each transcript preparation once.')
    require(prompts and len(prompts)==len(set(prompts)),'Select at least one codebook/prompt version.')
    concurrency=request.get('concurrency',8);require(type(concurrency) is int and 0<concurrency<=2**31-1,'Concurrency must be a positive integer.')
    before=int(request.get('preceding',1));after=int(request.get('following',0));require(min(before,after)>=0,'Context counts must be nonnegative.')
    model=request.get('model','gpt-6.1-sol');effort=request.get('reasoning','high');require(model and effort,'Select an explicit model and reasoning setting.')
    import configurations
    if not manual:configurations.normalize(repo,request|{'model':model,'reasoning':effort,'preceding':before,'following':after,'concurrency':concurrency})
    preset_id=request.get('based_on_preset_version_id')
    preset_settings=configurations.resolve(repo,preset_id) if preset_id else None
    prompt_rows=[];dims=[]
    for pid in prompts:
        p=repo.one('SELECT pv.*,cb.dimension_id,cb.version codebook_version,d.dimension_key,d.archived_at dimension_deleted_at FROM prompt_versions pv JOIN codebook_versions cb ON cb.id=pv.codebook_version_id JOIN dimensions d ON d.id=cb.dimension_id WHERE pv.id=?',(pid,))
        require(p,'Unknown prompt version.');require(not p['dimension_deleted_at'],'Restore this deleted dimension before starting a new run.');require(p['dimension_id'] not in dims,'Choose one prompt per dimension; use Experiment Bench to compare alternatives.');dims.append(p['dimension_id'])
        require(repo.one('SELECT * FROM project_codebooks WHERE project_id=? AND codebook_version_id=?',(project,p['codebook_version_id'])),'This codebook version is not enabled for the selected project.')
        if not manual:require(json.loads(p['compatible_method_json'])=={'preceding':before,'following':after},'The context settings are incompatible with '+p['version']+'. Create/select a compatible prompt version.')
        if not manual:require_current(p)
        prompt_rows.append(p)
    rid=uid();stamp=now();run_dir=repo.root/'Runs'/rid;run_dir.mkdir()
    engine_snapshot=run_dir/'Engine Snapshot';engine_snapshot.mkdir()
    for file in ROOT.iterdir():
        if file.is_file() and file.suffix in ['.py','.json','.sql']:shutil.copyfile(file,engine_snapshot/file.name)
    plan={'version':2,'coding_contract':CURRENT,'application':'Syntax','run_id':rid,'model':model,'reasoning':effort,'concurrency':concurrency,'preceding':before,'following':after,'schema_enabled':True,'cache_strategy':'automatic-stable-context','retry_additional_attempts':2,'retry_delays_seconds':[10,30],'timeout_seconds':1800,'working_directory':str(working_directory(repo)),'use_rerun_results':bool(request.get('use_rerun_results')),'targets':[],'engine_hashes':{p.name:digest(p.read_bytes()) for p in ROOT.glob('*.py')}}
    cwd=working_directory(repo);cwd.mkdir(parents=True,exist_ok=True);require(not cwd.is_symlink() and not list(cwd.iterdir()),'The shared coder working directory must be empty and unlinked.')
    if preset_id:
        plan['based_on_preset_version_id']=preset_id
        plan['preset_settings_unchanged']=all(request.get(k,{'preceding':1,'following':0}.get(k))==preset_settings[k] for k in ['prompt_ids','model','reasoning','concurrency','preceding','following'])
    with repo.transaction():
        repo.insert('runs',id=rid,project_id=project,name=request.get('name') or 'Coding run '+stamp[:16],kind=kind,execution_mode='manual' if manual else 'model',experiment_condition_id=condition,repetition=repetition,rerun_of_id=request.get('rerun_of_id'),concurrency=concurrency,configuration_snapshot_json=canonical(plan),state='draft' if manual else 'queued',queued_at=stamp,created_at=stamp)
        for prep_id in preps:
            prep=repo.one('''SELECT p.*,tr.transcript_id,t.session_id FROM preparations p JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id JOIN transcripts t ON t.id=tr.transcript_id JOIN project_sessions ps ON ps.session_id=t.session_id WHERE p.id=? AND ps.project_id=?''',(prep_id,project))
            require(prep and prep['integrity_status']=='valid','Preparation is invalid or outside the project.')
            for p in prompt_rows:
                cfg={'prompt_version_id':p['id'],'model':model,'reasoning':effort,'preceding':before,'following':after,'execution':'syntax-codex-exec-v2','coding_contract':CURRENT};h=digest(canonical(cfg));configuration=repo.one('SELECT id FROM configurations WHERE content_sha256=?',(h,))
                if not configuration and not manual:
                    cname=f"{p['dimension_key']} · {model} · {effort}";version=repo.one('SELECT COALESCE(MAX(version),0)+1 n FROM configurations WHERE name=?',(cname,))['n'];configuration={'id':uid()}
                    repo.insert('configurations',id=configuration['id'],name=cname,version=version,prompt_version_id=p['id'],provider='codex_chatgpt',mechanism='fresh-codex-exec',requested_model=model,reasoning_effort=effort,method_json=canonical({'version':1,'preceding_blocks':before,'following_blocks':after,'focal_responses_per_request':1,'input_renderer':'syntax-block-context-v2'}),execution_json=canonical({'adapter_version':2,'coding_contract':CURRENT,'schema_enabled':True,'retries':2,'timeout_seconds':1800,'cache_strategy':'automatic-stable-context'}),content_sha256=h,created_at=stamp)
                tid=uid();number=len(plan['targets'])+1;target_dir=run_dir/'Targets'/tid;target_dir.mkdir(parents=True);(target_dir/'Complete Requests').mkdir();(target_dir/'Raw Responses').mkdir()
                master=repo.read_asset(p['master_prompt_asset_id']).decode('utf-8');require(digest(master)==p['prompt_sha256'],'Master prompt hash mismatch.')
                atomic(target_dir/'Master Prompt.txt',master);atomic(target_dir/'Output Schema.json',p['schema_json']);atomic(target_dir/'Codebook Snapshot.json',repo.read_asset(repo.one('SELECT document_asset_id FROM codebook_versions WHERE id=?',(p['codebook_version_id'],))['document_asset_id']))
                repo.insert('run_targets',id=tid,run_id=rid,sequence=number,preparation_id=prep_id,configuration_id=None if manual else configuration['id'],dimension_id=p['dimension_id'],codebook_version_id=p['codebook_version_id'])
                blocks=repo.rows("SELECT b.*,s.role FROM blocks b JOIN speakers s ON s.id=b.speaker_id WHERE b.preparation_id=? AND s.role='participant' ORDER BY b.sequence",(prep_id,))
                require(blocks,'No eligible participant blocks.')
                for order,b in enumerate(blocks,1):
                    text,context=context_input(repo,prep,b,before,after);request_text=master+'\n\n'+text;task=uid()
                    if not manual:atomic(target_dir/'Complete Requests'/f'{order:05d}.txt',request_text)
                    repo.insert('tasks',id=task,run_target_id=tid,block_id=b['id'],input_order=order,input_text_asset_id=None if manual else repo.asset(text),complete_request_asset_id=None if manual else repo.asset(request_text),request_sha256=None if manual else digest(request_text),status='Pending')
                    for c in context:repo.insert('task_context',task_id=task,block_id=c['id'],position=c['sequence']-b['sequence'])
                plan['targets'].append({'id':tid,'preparation_id':prep_id,'preparation_hash':prep['content_sha256'],'transcript_id':prep['transcript_id'],'dimension_key':p['dimension_key'],'codebook_version_id':p['codebook_version_id'],'prompt_version_id':p['id'],'prompt_hash':p['prompt_sha256'],'schema_hash':p['schema_sha256'],'coding_contract':schema_contract(p['schema_json']),'tasks':len(blocks)})
        if not manual:
            import pricing
            pricing.bind(repo,rid)
        atomic(run_dir/'Frozen Plan.json',canonical(plan));repo.db.execute('UPDATE runs SET configuration_snapshot_json=?,manifest_asset_id=? WHERE id=?',(canonical(plan),repo.asset(canonical(plan)),rid))
    return {'run_id':rid,'targets':len(plan['targets']),'tasks':sum(t['tasks'] for t in plan['targets'])}

def experiments(repo,request):
    import configurations
    eid=uid();stamp=now();conditions=request['conditions'];require(len(conditions)>=2,'Add at least two experiment conditions.')
    reps=request.get('repetitions',1);require(type(reps) is int and 0<reps<=2**31-1,'Repetitions must be positive integers.')
    require(request.get('name','').strip(),'Name this experiment.')
    require(all(isinstance(c.get('name'),str) and c['name'].strip() for c in conditions),'Name every condition.')
    require(len({c['name'].strip().casefold() for c in conditions})==len(conditions),'Condition names must be unique.')
    dimensions=None
    for condition in conditions:
        settings=configurations.normalize(repo,condition)
        current={repo.one('SELECT cb.dimension_id FROM prompt_versions pv JOIN codebook_versions cb ON cb.id=pv.codebook_version_id WHERE pv.id=?',(p,))['dimension_id'] for p in settings['prompt_ids']}
        require(dimensions is None or current==dimensions,'Every condition must assess the same dimensions. Versions may differ.');dimensions=current
    existing={p.name for p in (repo.root/'Runs').iterdir()};runs=[]
    try:
        # No dispatch or visible partial experiment before every condition freezes.
        with repo.transaction():
            repo.insert('experiments',id=eid,project_id=request['project_id'],name=request['name'],purpose=request.get('purpose'),design_json=canonical(request),frozen_at=stamp,created_at=stamp)
            for i,condition in enumerate(conditions,1):
                setup=condition|{'project_id':request['project_id'],'preparation_ids':request['preparation_ids'],'name':request['name']+' · '+condition['name']+' · 1'}
                first=freeze(repo,setup);cid=uid()
                configs=repo.rows('SELECT DISTINCT configuration_id FROM run_targets WHERE run_id=? ORDER BY sequence',(first['run_id'],))
                repo.insert('experiment_conditions',id=cid,experiment_id=eid,name=condition['name'],sequence=i,configuration_id=configs[0]['configuration_id'],concurrency=condition['concurrency'])
                for sequence,c in enumerate(configs,1):repo.insert('experiment_condition_configurations',condition_id=cid,configuration_id=c['configuration_id'],sequence=sequence)
                repo.db.execute("UPDATE runs SET kind='experiment',experiment_condition_id=?,repetition=1 WHERE id=?",(cid,first['run_id']))
                runs.append(first['run_id'])
                for rep in range(2,reps+1):runs.append(freeze(repo,setup|{'name':request['name']+' · '+condition['name']+' · '+str(rep)},'experiment',cid,rep)['run_id'])
    except BaseException:
        for directory in (repo.root/'Runs').iterdir():
            if directory.name not in existing:shutil.rmtree(directory)
        raise
    return {'experiment_id':eid,'run_ids':runs}
