"""Fresh CLI attempts, separate synthetic preflight, shared pool, durable progress."""
from pathlib import Path
import asyncio,json,os,signal,subprocess,time
from common import now,uid,digest,canonical,atomic,require
from account import isolation_args, executable,environment,account
import sync_identity
from planning import task_data
from validation import validate
from coding_contract import LEGACY,CURRENT,schema_contract,working_directory
from results import accept,select_first
ROOT=Path(__file__).resolve().parent
# All keys are checked by the installed CLI; no sandbox/required rule bypass.
OVERRIDES={'approval_policy':'never','forced_login_method':'chatgpt','model_provider':'openai','web_search':'disabled','memories.use_memories':False,'memories.generate_memories':False,'project_doc_max_bytes':0,'features.shell_tool':False,'features.unified_exec':False,'features.view_image':False,'features.apps':False,'features.plugins':False,'features.multi_agent':False,'features.multi_agent_v2':False,'features.skill_search':False,'features.skip_host_skill_discovery':True,'features.unbounded_connection_retries':False}
FORBIDDEN_ITEMS={'command_execution','mcp_tool_call','web_search','file_change','tool_call','collab_agent_tool_call'}

def argv(cli,cwd,runtime,schema,model,reasoning):
    args=[cli,'exec','--ignore-user-config','--ephemeral','--skip-git-repo-check','--sandbox','read-only','--cd',str(cwd),'--model',model,'--json','--color','never','--output-schema',str(schema),'--output-last-message',str(runtime/'Final.txt')]
    values=OVERRIDES|{'model_reasoning_effort':reasoning,'sqlite_home':str(runtime/'state'),'log_dir':str(runtime/'logs')}
    for k,v in values.items():args+=['-c',k+'='+json.dumps(v)]
    return args+['-']

class Runner:
    def __init__(self,repo,notify=lambda:None,transport=None):
        self.repo=repo;self.notify=notify;self.transport=transport;self.active=None;self.processes={};self.pump_task=None;self.stopped_attempts=set()
    def queue(self):
        if not self.pump_task or self.pump_task.done():self.pump_task=asyncio.create_task(self.pump())
    async def pump(self):
        while True:
            run=self.repo.one("SELECT * FROM runs WHERE state='queued' AND execution_mode='model' AND id IN (SELECT run_id FROM run_ownership WHERE device_id=?) ORDER BY queued_at,created_at LIMIT 1",(self.repo.device['id'],))
            if not run:break
            self.active=run['id']
            try:await self.work(run)
            except asyncio.CancelledError:raise
            except Exception as e:
                self.repo.db.execute("UPDATE runs SET state='blocked' WHERE id=?",(run['id'],));self.repo.event('run_blocked',run['id'],error=str(e));self.notify()
            finally:self.active=None
    def action(self,run_id,action):
        run=self.repo.one('SELECT * FROM runs WHERE id=?',(run_id,));require(run,'Unknown run.');sync_identity.require_owner(self.repo,run_id)
        require(run['state'] not in ['completed','completed_with_failures'],'This run has finished. Create a new run to change its condition.')
        if action=='pause':
            state='pausing' if run['state'] in ['running','preflight'] else 'paused'
        elif action=='resume':
            require(run['state'] in ['paused','blocked','cancelled'],'This run is not paused/blocked.')
            self.recover(run_id);state='queued'
        elif action=='stop':
            state='cancelling'
            for a in self.repo.rows("SELECT id FROM attempts WHERE run_id=? AND state='running'",(run_id,)):
                self.stopped_attempts.add(a['id']);proc=self.processes.get(a['id'])
                if proc and proc.returncode is None:os.killpg(proc.pid,signal.SIGTERM)
        elif action=='cancel':state='cancelling' if run['state'] in ['running','preflight','pausing'] else 'cancelled'
        else:raise ValueError('Unknown run action.')
        self.repo.db.execute('UPDATE runs SET state=? WHERE id=?',(state,run_id));self.repo.event('run_'+action,run_id);self.notify()
        if action=='resume':self.queue()
        return {'ok':True}
    def recover(self,run_id):
        sync_identity.require_owner(self.repo,run_id)
        r=self.repo
        for a in r.rows("SELECT a.* FROM attempts a WHERE a.run_id=? AND a.state IN ('dispatched','running')",(run_id,)):
            directory=r.root/a['runtime_relative_path'];pidfile=directory/'Process.json'
            if pidfile.exists():
                record=json.loads(pidfile.read_text());pid=record['pid']
                try:
                    cmd=subprocess.check_output(['ps','-p',str(pid),'-o','command='],text=True).strip()
                    require(not cmd or str(directory/'Final.txt') not in cmd,'A previous coding process is still active. Wait for it to finish before resuming.')
                except subprocess.CalledProcessError:pass
            final=directory/'Final.txt'
            if a['kind']=='participant' and final.is_file():
                raw=final.read_bytes();r.db.execute('UPDATE attempts SET raw_response_asset_id=?,finished_at=? WHERE id=?',(r.asset(raw),now(),a['id']))
                try:self.accept_final(a['task_id'],a['id'],raw.decode('utf-8'));state='valid'
                except Exception as e:
                    state='validation_failed';r.db.execute("UPDATE tasks SET status='Validation Failed',status_reason=? WHERE id=?",(str(e),a['task_id']))
                r.db.execute('UPDATE attempts SET state=? WHERE id=?',(state,a['id']))
            else:
                r.db.execute("UPDATE attempts SET state='interrupted',finished_at=? WHERE id=?",(now(),a['id']))
                if a['task_id']:r.db.execute("UPDATE tasks SET status='Pending',status_reason='Recovered after interruption' WHERE id=?",(a['task_id'],))
        r.db.commit()
        # Revalidate every saved success; never recode a missing/changed success silently.
        for a in r.rows("SELECT a.* FROM attempts a WHERE a.run_id=? AND a.kind='participant' AND a.state='valid'",(run_id,)):
            data=task_data(r,a['task_id']);raw=r.read_asset(a['raw_response_asset_id']).decode('utf-8')
            validate(raw,data['expected'],data['sentences'],[c['code_key'] for c in data['codes']],json.loads(data['assignment_order_json'])['rule'])
    def accept_final(self,task_id,attempt_id,text):
        d=task_data(self.repo,task_id);obj=validate(text,d['expected'],d['sentences'],[c['code_key'] for c in d['codes']],json.loads(d['assignment_order_json'])['rule'])
        existing=self.repo.one('SELECT id FROM assessments WHERE attempt_id=? AND task_id=?',(attempt_id,task_id))
        if existing:
            # Recovery may find an assessment committed before its completion log.
            # It must not insert it again or replace a later manual selection.
            from results import detail
            saved=detail(self.repo,existing['id']);original=saved['task']['expected']|{'outcome':saved['assessment']['outcome'],'assignments':[{'code':x['code_key'],'source_sentence_ids':[s['sentence_label'] for s in x['sentences']]} for x in saved['assignments']]}
            require(canonical(original)==canonical(obj),'Saved assessment differs from the original final response.')
            self.repo.db.execute("UPDATE tasks SET status='Valid',status_reason=NULL WHERE id=?",(task_id,));self.repo.db.commit();return existing['id']
        return accept(self.repo,task_id,obj,attempt_id)
    async def invocation(self,run,task=None,smoke_key=None,schema=None,smoke_text=None):
        r=self.repo;aid=uid();number=(r.one('SELECT count(*) n FROM attempts WHERE task_id=?',(task['id'],))['n']+1) if task else 1
        rel=Path('Runs')/run['id']/('Attempts' if task else 'Smoke Tests')/aid;directory=r.root/rel;directory.mkdir(parents=True)
        kind='participant' if task else 'smoke';dispatch=now();started=now();clock=time.monotonic();raw=None;err=None;usage={};session=None;exit_status=None;fatal=False;contract=None
        r.insert('attempts',id=aid,run_id=run['id'],task_id=task['id'] if task else None,kind=kind,smoke_key=smoke_key,number=number,runtime_relative_path=str(rel),dispatch_at=dispatch,started_at=started,state='running')
        if task:r.db.execute("UPDATE tasks SET status='Running' WHERE id=?",(task['id'],))
        r.event('attempt_started',run['id'],aid,task_id=task['id'] if task else None,attempt_kind=kind,number=number);self.notify()
        plan=json.loads(run['configuration_snapshot_json']);cwd=Path(plan.get('working_directory',str(r.root/'Coding Work/empty')))
        try:
            require(not list(cwd.iterdir()),'The shared coder working directory is not empty.')
            if task:
                text=r.read_asset(task['complete_request_asset_id']).decode('utf-8');require(digest(text)==task['request_sha256'],'Saved request hash changed.')
                saved=r.root/'Runs'/run['id']/'Targets'/task['run_target_id']/'Complete Requests'/f"{task['input_order']:05d}.txt"
                require(saved.read_bytes()==text.encode('utf-8'),'Saved assembled request differs from submitted request.')
                schema_text=task_data(r,task['id'])['schema_json']
            else:text=smoke_text;schema_text=schema
            contract=schema_contract(schema_text)
            schema_dir=r.root/'Execution Profiles'/digest(schema_text);schema_dir.mkdir(parents=True,exist_ok=True);schema_path=schema_dir/'Schema.json'
            if schema_path.exists():require(schema_path.read_text()==schema_text,'Frozen output schema changed.')
            else:atomic(schema_path,schema_text)
            if not task:atomic(directory/'Request.txt',text)
            if self.transport:
                result=await self.transport(text,task,smoke_key);raw=result.get('raw');usage=result.get('usage',{});session=result['session_id'];exit_status=result.get('exit_status',0);atomic(directory/'Events.jsonl',canonical(result)+'\n');atomic(directory/'Diagnostics.txt',result.get('diagnostics',''))
            else:
                cli=plan['cli']['path'];require(digest(Path(cli).read_bytes())==plan['cli']['sha256'],'Codex executable changed. Start a new run condition.')
                args=argv(cli,cwd,directory,schema_path,plan['model'],plan['reasoning']);args[1:1]=isolation_args();env=environment();(directory/'tmp').mkdir();env['TMPDIR']=str(directory/'tmp')
                atomic(directory/'Execution.json',canonical({'argv':args,'working_directory':str(cwd),'stdin_sha256':digest(text),'requested_model':plan['model'],'reasoning':plan['reasoning'],'environment_keys':sorted(env),'cache':'automatic; no explicit key/retention control','required_security_rules':'retained'}))
                proc=await asyncio.create_subprocess_exec(*args,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,env=env,start_new_session=True,limit=8*1024*1024)
                self.processes[aid]=proc
                if aid in self.stopped_attempts:os.killpg(proc.pid,signal.SIGTERM)
                atomic(directory/'Process.json',canonical({'pid':proc.pid,'started_at':started}))
                proc.stdin.write(text.encode('utf-8'));await proc.stdin.drain();proc.stdin.close()
                events=[];tools=[]
                async def read_events():
                    nonlocal session,usage
                    with (directory/'Events.jsonl').open('wb',buffering=0) as f:
                        while line:=await proc.stdout.readline():
                            f.write(line)
                            try:
                                event=json.loads(line);events.append(event)
                                if event.get('type')=='thread.started':session=event.get('thread_id')
                                if event.get('type')=='turn.completed':usage=event.get('usage') or {}
                                if event.get('item',{}).get('type') in FORBIDDEN_ITEMS:tools.append(event['item']['type'])
                            except json.JSONDecodeError:pass
                async def read_errors():
                    with (directory/'Diagnostics.txt').open('wb',buffering=0) as f:
                        while chunk:=await proc.stderr.read(16384):f.write(chunk)
                try:await asyncio.wait_for(asyncio.gather(read_events(),read_errors(),proc.wait()),plan.get('timeout_seconds',1800))
                except BaseException:
                    if proc.returncode is None:
                        os.killpg(proc.pid,signal.SIGTERM)
                        try:await asyncio.wait_for(proc.wait(),3)
                        except asyncio.TimeoutError:os.killpg(proc.pid,signal.SIGKILL);await proc.wait()
                    raise
                exit_status=proc.returncode
                if (directory/'Final.txt').exists():raw=(directory/'Final.txt').read_bytes().decode('utf-8')
                require(not tools,'Coding attempted forbidden tools: '+', '.join(tools))
                diagnostics=(directory/'Diagnostics.txt').read_text(errors='replace')
                if exit_status and raw is None:
                    last=[e for e in events if e.get('type') in ['error','turn.failed']];err=canonical(last[-1]) if last else diagnostics[-1600:] or 'CLI exited without a final response.'
                    fatal=any(k in err.lower() for k in ['unauthorized','authentication','not supported','not found','not available','rate limit','usage limit','unknown model','invalid api key'])
            if raw is not None:
                if not session or r.one('SELECT id FROM attempts WHERE session_id=? AND id<>?',(session,aid)):
                    original_session=session;session=None;raise ValueError('Missing or reused independent session identifier: '+str(original_session))
                atomic(directory/'Final.txt',raw)
                if task:
                    targetraw=r.root/'Runs'/run['id']/'Targets'/task['run_target_id']/'Raw Responses'/f"{task['input_order']:05d}_attempt-{number}_{aid}.txt";atomic(targetraw,raw)
                try:
                    if task:self.accept_final(task['id'],aid,raw)
                    else:
                        sc=json.loads(schema_text);expected={'dimension_id':sc['properties']['dimension_id']['enum'][0],'codebook_version':sc['properties']['codebook_version']['enum'][0]}
                        if schema_contract(sc)==LEGACY:expected={'transcript_id':smoke_key,'focal_block_id':'B_SYNTHETIC'}|expected
                        obj=validate(raw,expected,[],[]);require(obj['outcome']=='No Applicable Code' and obj['assignments']==[],'Incorrect synthetic assessment.')
                    state='valid'
                except Exception as e:state='validation_failed';err=str(e)
            else:state='request_failed';err=err or 'No final response was received.'
        except asyncio.CancelledError:
            state='interrupted';err='Attempt interrupted.'
        except Exception as e:
            state='request_failed';err=str(e);fatal=not isinstance(e,(asyncio.TimeoutError,ConnectionError,OSError))
        finally:self.processes.pop(aid,None)
        if aid in self.stopped_attempts and raw is None:state='interrupted';err='Stopped by user.';fatal=False
        self.stopped_attempts.discard(aid)
        if session and r.one('SELECT id FROM attempts WHERE session_id=? AND id<>?',(session,aid)):err='Reused session identifier: '+session;session=None;state='request_failed';fatal=True
        finished=now();duration=time.monotonic()-clock
        events_path=directory/'Events.jsonl';diag_path=directory/'Diagnostics.txt'
        if not events_path.exists():atomic(events_path,'')
        if not diag_path.exists():atomic(diag_path,err or '')
        with r.transaction():
            updates={'finished_at':finished,'duration_seconds':duration,'exit_status':exit_status,'state':state,'session_id':session,'raw_response_asset_id':r.asset(raw) if raw is not None else None,'events_asset_id':r.asset(events_path.read_bytes()),'diagnostics_asset_id':r.asset(diag_path.read_bytes()),'input_tokens':usage.get('input_tokens'),'cached_input_tokens':usage.get('cached_input_tokens'),'output_tokens':usage.get('output_tokens'),'reasoning_tokens':usage.get('reasoning_output_tokens',usage.get('reasoning_tokens')),'error_details':err,'error_kind':state if err else None}
            r.db.execute('UPDATE attempts SET '+','.join(k+'=?' for k in updates)+' WHERE id=?',(*updates.values(),aid))
            if task and state!='valid':r.db.execute('UPDATE tasks SET status=?,status_reason=? WHERE id=?',('Validation Failed' if state=='validation_failed' else 'Request Failed' if state=='request_failed' else 'Pending',err,task['id']))
        record={'attempt_id':aid,'task_id':task['id'] if task else None,'kind':kind,'number':number,'coding_contract':contract,'smoke_key':smoke_key,'dispatch_at':dispatch,'started_at':started,'finished_at':finished,'duration_seconds':duration,'exit_status':exit_status,'state':state,'session_id':session,'usage':usage,'error':err,'response_received':raw is not None}
        atomic(directory/'Attempt.json',canonical(record));r.event('attempt_finished',run['id'],aid,record=record);self.progress(run['id']);self.notify()
        return {'state':state,'fatal':fatal,'error':err,'attempt_id':aid}
    def progress(self,run_id):
        r=self.repo;run=r.one('SELECT * FROM runs WHERE id=?',(run_id,));tasks=r.rows('SELECT t.* FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? ORDER BY rt.sequence,t.input_order',(run_id,))
        attempts=r.rows('SELECT * FROM attempts WHERE run_id=? ORDER BY started_at,id',(run_id,));events=r.rows('SELECT * FROM events WHERE run_id=? ORDER BY sequence',(run_id,));folder=r.root/'Runs'/run_id
        atomic(folder/'Progress.json',canonical({'run_id':run_id,'state':run['state'],'tasks':tasks}))
        atomic(folder/'Processing Log.jsonl',''.join(canonical(a)+'\n' for a in attempts));atomic(folder/'Failures.jsonl',''.join(canonical(a)+'\n' for a in attempts if a['state'] in ['request_failed','validation_failed','interrupted']))
        atomic(folder/'Events.jsonl',''.join(canonical(e)+'\n' for e in events))
        def usage(kind):
            values=[a for a in attempts if a['kind']==kind];out={'attempt_count':len(values)}
            for key in ['input_tokens','cached_input_tokens','output_tokens','reasoning_tokens']:
                known=[a[key] for a in values if a[key] is not None];out[key]={'value':sum(known) if known else None,'measured_attempts':len(known)}
            pairs=[a for a in values if a['input_tokens'] is not None and a['cached_input_tokens'] is not None];den=sum(a['input_tokens'] for a in pairs)
            out['cached_share']=sum(a['cached_input_tokens'] for a in pairs)/den if den else None;out['cache_measured_attempts']=len(pairs);return out
        participant=[a for a in attempts if a['kind']=='participant'];smokes=[a for a in attempts if a['kind']=='smoke']
        from datetime import datetime
        def elapsed(values):
            starts=[a['started_at'] for a in values if a['started_at']];ends=[a['finished_at'] for a in values if a['finished_at']]
            return (datetime.fromisoformat(max(ends))-datetime.fromisoformat(min(starts))).total_seconds() if starts and ends else None
        timeline=[]
        for a in attempts:
            if a['started_at']:timeline.append((a['started_at'],1))
            if a['finished_at']:timeline.append((a['finished_at'],-1))
        active=0;maximum=0
        for _,delta in sorted(timeline,key=lambda v:(v[0],v[1])):active+=delta;maximum=max(maximum,active)
        def observed(values):
            points=[]
            for a in values:
                if a['started_at']:points.append((a['started_at'],1))
                if a['finished_at']:points.append((a['finished_at'],-1))
            active=0;result=0
            for _,delta in sorted(points,key=lambda x:(x[0],x[1])):active+=delta;result=max(result,active)
            return result
        manifest={'coding_contracts':list(dict.fromkeys(task_data(r,t['id'])['coding_contract'] for t in tasks)),'run_id':run_id,'run_started_at':run['started_at'],'run_finished_at':run['finished_at'],'output_filenames':['Frozen Plan.json','Progress.json','Processing Log.jsonl','Failures.jsonl','Events.jsonl','Run Manifest.json','Engine Snapshot/','Targets/','Attempts/','Smoke Tests/'],'state':run['state'],'condition':json.loads(run['configuration_snapshot_json']),'configured_concurrency':run['concurrency'],'observed_maximum_concurrency':observed(participant),'observed_smoke_concurrency':observed(smokes),'observed_all_attempts_concurrency':maximum,'status_counts':{state:sum(t['status']==state for t in tasks) for state in ['Pending','Running','Valid','Request Failed','Validation Failed']},'participant_wall_seconds':elapsed(participant),'sum_participant_attempt_seconds':sum(a['duration_seconds'] or 0 for a in participant),'smoke_wall_seconds':elapsed(smokes),'participant_usage':usage('participant'),'smoke_usage':usage('smoke'),'cost':None,'cost_note':'ChatGPT subscription processing; no separately metered API cost exposed.','effective_model_snapshot':None,'effective_reasoning':None,'service_tier':None,'cache_controls':'Automatic; explicit cache key/retention unavailable.','completed':not any(t['status'] in ['Pending','Running'] for t in tasks)}
        consolidation=folder/'Consolidation.json'
        manifest['context_variations']=['Independent session identifiers','Per-attempt runtime, log, state and temporary paths','Authentic CLI/OS/security context not fully exposed by the mechanism']
        manifest['consolidation']=json.loads(consolidation.read_text()) if consolidation.exists() else None
        manifest['request_failure_attempt_seconds']=sum(a['duration_seconds'] or 0 for a in attempts if a['state']=='request_failed')
        manifest['retry_wait_events']=[e for e in events if e['kind']=='retry_wait']
        manifest['interruption_attempts']=[{'attempt_id':a['id'],'started_at':a['started_at'],'finished_at':a['finished_at'],'duration_seconds':a['duration_seconds']} for a in attempts if a['state']=='interrupted']
        atomic(folder/'Run Manifest.json',canonical(manifest))
        import pricing
        pricing.update_progress(r,run_id)
    def verify_condition(self,run,plan):
        r=self.repo;folder=r.root/'Runs'/run['id'];changed={}
        for file,h in plan['engine_hashes'].items():
            require(Path(file).name==file,'Invalid frozen engine filename.')
            snapshot=folder/'Engine Snapshot'/file
            require(snapshot.is_file() and digest(snapshot.read_bytes())==h,'Frozen engine snapshot changed.')
            current=digest((ROOT/file).read_bytes()) if (ROOT/file).exists() else None
            if current!=h:changed[file]=current
        for target in plan['targets']:
            path=folder/'Targets'/target['id']
            require(digest((path/'Master Prompt.txt').read_bytes())==target['prompt_hash'],'Frozen master prompt changed.')
            require(digest((path/'Output Schema.json').read_bytes())==target['schema_hash'],'Frozen output schema changed.')
        if changed:
            # Explicit compatibility path for pre-v2 frozen runs. Their original wire schema,
            # prompt, CLI/security settings and request bytes are still used, not upgraded.
            require(plan['version']==1 and 'coding_contract' not in plan and all(schema_contract((folder/'Targets'/t['id']/'Output Schema.json').read_text())==LEGACY for t in plan['targets']),
                'Execution engine changed; preserve this run and start a new condition.')
            import ast
            try:
                tree=ast.parse((folder/'Engine Snapshot/execution.py').read_text())
                profiles=[ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='OVERRIDES' for target in node.targets)]
            except (ValueError,SyntaxError):profiles=[]
            require(profiles==[OVERRIDES] and plan.get('security_profile',OVERRIDES)==OVERRIDES,'The frozen security profile is incompatible. Preserve this run and start a new condition.')
            hashes={p.name:digest(p.read_bytes()) for p in ROOT.glob('*.py')}
            if plan.get('compatibility_engine_hashes')!=hashes:
                r.event('legacy_contract_continuation',run['id'],contract=LEGACY,current_engine_hashes=hashes,original_engine_hashes=plan['engine_hashes'])
                plan['compatibility_engine_hashes']=hashes

    async def work(self,run):
        sync_identity.require_owner(self.repo,run['id'])
        r=self.repo;plan=json.loads(run['configuration_snapshot_json']);expected_cwd=working_directory(r) if plan.get('coding_contract')==CURRENT else r.root/'Coding Work/empty'
        require(plan.get('working_directory',str(expected_cwd))==str(expected_cwd),'The coding working-directory location changed. Preserve this run and start a new condition.')
        limit=run['concurrency'];cwd=expected_cwd;require(not cwd.is_symlink() and not list(cwd.iterdir()),'Coder working directory is not empty.')
        self.verify_condition(run,plan)
        if not self.transport:
            cli=executable(r.setting('codex_path'));info=await account(cli);require(info['connected'],'Sign in with ChatGPT in Settings before coding.')
            model=next((m for m in info['models'] if m['id']==plan['model']),None);require(model,'The requested model is unavailable: '+plan['model']);require(plan['reasoning'] in model['reasoning'],'The requested reasoning setting is unavailable.')
            version=await asyncio.create_subprocess_exec(cli,'--version',stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE);out,_=await version.communicate()
            observed={'path':cli,'version':out.decode().strip(),'sha256':digest(Path(cli).read_bytes())}
            if 'cli' in plan:require(plan['cli']==observed,'CLI version/binary changed. Start a new condition.')
            else:plan['cli']=observed
        else:plan['transport']='synthetic test fixture; no model called';plan['retry_delays_seconds']=[0,0]
        plan['security_profile']=OVERRIDES;run['configuration_snapshot_json']=canonical(plan)
        r.db.execute("UPDATE runs SET state='preflight',started_at=COALESCE(started_at,?),configuration_snapshot_json=? WHERE id=?",(now(),canonical(plan),run['id']));r.db.commit();atomic(r.root/'Runs'/run['id']/'Frozen Plan.json',canonical(plan));self.notify()
        # Preflight each distinct schema using N fresh simultaneous synthetic requests.
        schemas=list(dict.fromkeys(x['schema_json'] for x in r.rows('SELECT pv.schema_json FROM run_targets rt JOIN configurations c ON c.id=rt.configuration_id JOIN prompt_versions pv ON pv.id=c.prompt_version_id WHERE rt.run_id=?',(run['id'],))))
        for schema in schemas:
            sc=json.loads(schema);dim=sc['properties']['dimension_id']['enum'][0];cb=sc['properties']['codebook_version']['enum'][0]
            batch=[]
            for i in range(limit):
                key='SYNTHETIC_'+uid();response={'dimension_id':dim,'codebook_version':cb,'outcome':'No Applicable Code','assignments':[]}
                if schema_contract(sc)==LEGACY:response={'transcript_id':key,'focal_block_id':'B_SYNTHETIC'}|response
                batch.append(self.invocation(run,smoke_key=key,schema=schema,smoke_text='Synthetic connection test. No participant content. Return exactly this JSON object, with no other text:\n'+canonical(response)))
            tested=await asyncio.gather(*batch)
            require(all(x['state']=='valid' for x in tested),'Synthetic connection/isolation tests failed. Participant requests have not started.')
        state=r.one('SELECT state FROM runs WHERE id=?',(run['id'],))['state']
        if state in ['pausing','cancelling']:
            r.db.execute('UPDATE runs SET state=? WHERE id=?',('paused' if state=='pausing' else 'cancelled',run['id']));r.db.commit();self.progress(run['id']);self.notify();return
        r.db.execute("UPDATE runs SET state='running' WHERE id=?",(run['id'],));r.db.commit();self.notify()
        pending=r.rows("SELECT t.* FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? AND t.status='Pending' ORDER BY rt.sequence,t.input_order",(run['id'],));running={};retry_at={};failed_fatal=False;canonical_order={t['id']:i for i,t in enumerate(pending)}
        while pending or running:
            state=r.one('SELECT state FROM runs WHERE id=?',(run['id'],))['state']
            if state not in ['running'] and not running:break
            while len(running)<limit and state=='running' and not failed_fatal:
                index=next((i for i,t in enumerate(pending) if retry_at.get(t['id'],0)<=time.monotonic()),None)
                if index is None:break
                task=pending.pop(index)
                if r.one('SELECT count(*) n FROM attempts WHERE task_id=?',(task['id'],))['n']>=3:
                    r.db.execute("UPDATE tasks SET status='Request Failed',status_reason='Fresh-attempt limit reached after interruption.' WHERE id=?",(task['id'],));r.db.commit();continue
                job=asyncio.create_task(self.invocation(run,task));running[job]=task
            if not running:
                if pending and state=='running' and not failed_fatal:await asyncio.sleep(min(1,max(0.01,min(retry_at.get(t['id'],time.monotonic()) for t in pending)-time.monotonic())));continue
                break
            done,_=await asyncio.wait(running,return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                task=running.pop(job);result=job.result()
                if result['fatal']:
                    failed_fatal=True;r.db.execute("UPDATE runs SET state='blocked' WHERE id=?",(run['id'],));r.db.commit()
                elif result['state']=='request_failed':
                    count=r.one('SELECT count(*) n FROM attempts WHERE task_id=?',(task['id'],))['n']
                    if count<3:
                        retry_delay=plan.get('retry_delays_seconds',[10,30])[count-1]
                        retry_at[task['id']]=time.monotonic()+retry_delay;pending.append(task);pending.sort(key=lambda x:canonical_order[x['id']]);r.db.execute("UPDATE tasks SET status='Pending' WHERE id=?",(task['id'],));r.event('retry_wait',run['id'],task_id=task['id'],seconds=retry_delay)
            self.progress(run['id']);self.notify()
        state=r.one('SELECT state FROM runs WHERE id=?',(run['id'],))['state']
        if state=='pausing':state='paused'
        elif state=='cancelling':state='cancelled'
        elif state=='running':state='completed_with_failures' if r.one("SELECT t.id FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? AND t.status IN ('Request Failed','Validation Failed') LIMIT 1",(run['id'],)) else 'completed'
        r.db.execute('UPDATE runs SET state=?,finished_at=? WHERE id=?',(state,now() if state.startswith('completed') else None,run['id']));r.db.commit()
        if state.startswith('completed'):
            select_first(r,run['id']);consolidation_start=now();clock=time.monotonic();self.write_results(run['id']);atomic(r.root/'Runs'/run['id']/'Consolidation.json',canonical({'started_at':consolidation_start,'finished_at':now(),'elapsed_seconds':time.monotonic()-clock}))
        self.progress(run['id']);self.notify()
    def write_results(self,run_id):
        from results import detail
        r=self.repo
        for target in r.rows('SELECT * FROM run_targets WHERE run_id=? ORDER BY sequence',(run_id,)):
            records=[];index=[]
            rows=r.rows('SELECT a.id,t.id task_id FROM assessments a JOIN tasks t ON t.id=a.task_id WHERE t.run_target_id=? AND a.origin=\'model\' ORDER BY t.input_order',(target['id'],))
            for row in rows:
                d=detail(r,row['id']);t=d['task'];obj=t['expected']|{'outcome':d['assessment']['outcome'],'assignments':[{'code':a['code_key'],'source_sentence_ids':[s['sentence_label'] for s in a['sentences']]} for a in d['assignments']]};records.append(canonical(obj));index.append(canonical({'line':len(records),'assessment_id':row['id'],'task_id':row['task_id'],'run_target_id':target['id'],'run_id':run_id,'transcript_id':t['source_transcript_id'],'focal_block_id':t['block_label'],'coding_contract':t['coding_contract']}))
            directory=r.root/'Runs'/run_id/'Targets'/target['id'];atomic(directory/'Results.jsonl','\n'.join(records)+('\n' if records else ''));atomic(directory/'Result Index.jsonl','\n'.join(index)+('\n' if index else ''))
