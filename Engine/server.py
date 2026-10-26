#!/usr/bin/env python3
"""Syntax local stdio service. One event loop owns database writes."""
import argparse,asyncio,json,sys,traceback
from pathlib import Path
from common import now,uid,canonical,require
from repository import Repository
import research,importing,codebooks,codebook_drafts,configurations,experiments,planning,results,exporting,pricing,run_inspection,library_storage,update_safety,library_sync,sync_identity
from execution import Runner
import development
from account import account,executable

MUTATIONS={'set_person_role','save_record','save_profile','save_relationship','save_research_field','import_transcript','codebook_save','codebook_delete','codebook_restore','codebook_draft','codebook_draft_discard','codebook_draft_publish','configuration_save','configuration_archive','link_project_person','link_project_organization','permit_codebook','queue_run','queue_experiment','manual_save','select_target','annotation','pricing_refresh','estimate_run'}

class Application:
    def __init__(self,library,resources,emit=lambda obj:None,seed_starter=True):
        self.update_prepared=False
        development.safe_path(library,managed=True)
        self.repo=Repository(library);self.resources=Path(resources);self.emit=emit;self.runner=development.runner(self.repo,self.changed)
        self.repo.db.execute("UPDATE runs SET state='blocked' WHERE state IN ('running','preflight','pausing','cancelling') AND id IN (SELECT run_id FROM run_ownership WHERE device_id=?)",(self.repo.device['id'],));self.repo.db.commit()
        starter=self.resources/'LOC-0.3 Master Prompt.txt'
        if seed_starter and not self.repo.one('SELECT id FROM dimensions LIMIT 1') and starter.exists():
            value=codebooks.inspect_prompt(starter.read_bytes().decode('utf-8'));value['name']='Locus of Control';codebooks.save(self.repo,value)
    def cloud_guard(self):
        import time
        policy=getattr(self,'cloud_permission',{})
        connection=self.repo.root/'Workspace Sync/Cloud Connection.json'
        if connection.exists():
            value=json.loads(connection.read_text())
            if value.get('shared',False) or value.get('scope')=='shared':
                require(value.get('enabled',False),'Resume shared-library sync before editing. Saved data remains available to browse and export.')
                require(policy.get('library_id')==self.repo.one('SELECT id FROM library')['id'] and policy.get('expires_at',0)>time.time(),'Reserve editing in Settings → Storage → iCloud before changing this shared library.')
        require(not library_sync.setting(self.repo,'apply_error'),'Incoming library changes need attention before editing. Open Settings → Storage → iCloud.')

    def storage_idle(self):
        library_storage.idle(self.repo)
        require(not self.runner.pump_task or self.runner.pump_task.done(),'Let the coding queue finish pausing before managing storage.')
    def switch_library(self,path,create=False,name=None):
        development.safe_path(path,managed=True)
        self.storage_idle();target=Path(path).expanduser().resolve()
        require(target!=self.repo.root,'This library is already open.')
        require(not (target/'Backup Manifest.json').exists(),'Restore this backup into a new library before opening it.')
        require(not target.is_relative_to(self.repo.root) and not self.repo.root.is_relative_to(target),'Libraries must have separate directories.')
        if create:
            require(not target.exists(),'Choose a new library location.')
            target.mkdir(parents=True)
        else:
            require(not (target/'Backup Manifest.json').exists(),'Restore this backup into a new library before opening it.')
            library_storage.verify(target)
        replacement=None
        try:
            replacement=Repository(target)
            if create:
                meta=json.loads((target/'Library.json').read_text());meta['name']=name or target.stem
                from common import atomic
                atomic(target/'Library.json',canonical(meta))
            # Recover interrupted runs visibly, but never resume dispatch on switching.
            replacement.db.execute("UPDATE runs SET state='blocked' WHERE state IN ('running','preflight','pausing','cancelling','queued') AND execution_mode='model' AND id IN (SELECT run_id FROM run_ownership WHERE device_id=?)",(replacement.device['id'],))
            replacement.db.commit()
            library_storage.verify(target)
        except BaseException:
            if replacement:replacement.close()
            raise
        old=self.repo;self.repo=replacement;self.runner=development.runner(replacement,self.changed);old.close()
        self.changed();return library_storage.status(replacement)
    def changed(self):self.emit({'event':'changed'})
    def snapshot(self):
        r=self.repo
        return {'research_fields':r.rows('SELECT * FROM research_fields ORDER BY label'),'research_values':r.rows('SELECT * FROM research_values'),'library_path':str(r.root),'projects':r.rows('SELECT * FROM projects WHERE archived_at IS NULL ORDER BY name'),'people':r.rows('SELECT * FROM people WHERE archived_at IS NULL ORDER BY display_name'),'organizations':r.rows('SELECT * FROM organizations WHERE archived_at IS NULL ORDER BY name'),'session_types':r.rows('SELECT * FROM session_types WHERE archived_at IS NULL ORDER BY name'),'sessions':r.rows('SELECT * FROM sessions WHERE archived_at IS NULL ORDER BY occurred_on,title'),'project_people':r.rows('SELECT * FROM project_people'),'project_sessions':r.rows('SELECT * FROM project_sessions'),'project_organizations':r.rows('SELECT po.*,o.name organization_name FROM project_organizations po JOIN organizations o ON o.id=po.organization_id'),'session_people':r.rows('SELECT sp.*,p.display_name FROM session_people sp JOIN people p ON p.id=sp.person_id'),'affiliations':r.rows('SELECT a.*,o.name organization_name,p.display_name FROM affiliations a JOIN organizations o ON o.id=a.organization_id JOIN people p ON p.id=a.person_id'),
        'transcripts':r.rows('''SELECT t.*,s.title session_title,s.session_type_id,s.occurred_on,tr.revision_number,p.id preparation_id,p.source_transcript_id,p.integrity_status,
        (SELECT count(*) FROM blocks b WHERE b.preparation_id=p.id) block_count,
        (SELECT count(*) FROM blocks b JOIN speakers sp ON sp.id=b.speaker_id WHERE b.preparation_id=p.id AND sp.role='participant') focal_count
        FROM transcripts t JOIN sessions s ON s.id=t.session_id JOIN transcript_revisions tr ON tr.id=t.current_revision_id LEFT JOIN preparations p ON p.transcript_revision_id=tr.id WHERE t.archived_at IS NULL ORDER BY s.occurred_on,t.title'''),
        'dimensions':r.rows('''SELECT d.*,(SELECT count(*) FROM codebook_versions cb JOIN prompt_versions pv ON pv.codebook_version_id=cb.id WHERE cb.dimension_id=d.id) version_count FROM dimensions d WHERE d.archived_at IS NULL ORDER BY d.name'''),
        'deleted_dimensions':r.rows('''SELECT d.*,(SELECT count(*) FROM codebook_versions cb JOIN prompt_versions pv ON pv.codebook_version_id=cb.id WHERE cb.dimension_id=d.id) version_count FROM dimensions d WHERE d.archived_at IS NOT NULL ORDER BY d.name'''),
        'prompts':codebooks.published_prompts(r),
        'configuration_presets':configurations.listing(r,True),'codebook_drafts':r.rows('SELECT * FROM codebook_drafts ORDER BY updated_at DESC'),'project_codebooks':r.rows('SELECT * FROM project_codebooks'),
        'runs':[sync_identity.describe(r,x) for x in r.rows('''SELECT r.*,p.name project_name,(SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id) task_count,
        (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND t.status='Valid') valid_count,
        (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND t.status='Running') active_count,
        (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND t.status IN ('Request Failed','Validation Failed')) failure_count FROM runs r JOIN projects p ON p.id=r.project_id ORDER BY r.created_at DESC''')],
        'result_selections':r.rows('SELECT * FROM result_selections'),'experiment_conditions':r.rows('SELECT * FROM experiment_conditions'),'experiments':r.rows('SELECT * FROM experiments ORDER BY created_at DESC'),'settings':{'codex_path':r.setting('codex_path',''),'default_model':r.setting('default_model','gpt-6.1-sol'),'default_reasoning':r.setting('default_reasoning','high'),'default_concurrency':r.setting('default_concurrency',8)}}
    async def call(self,method,p):
        development.guard(method,p)
        if method=="development_scenario":
            require(development.simulated(),"Simulation controls require a simulated workspace.")
            require(p.get("scenario") in ["normal","slow","request_failure","invalid_response"],"Unknown simulation scenario.")
            self.repo.set_setting("development_scenario",p["scenario"]);return {"ok":True}
        if method=="account" and development.simulated():
            return {"connected":True,"type":"simulation","plan":"Simulated; no account accessed","models":[{"id":"gpt-6.1-sol","name":"Simulated gpt-6.1-sol","reasoning":["low","medium","high"]}]}
        if method=='update_status':return update_safety.status(self)
        if method=='update_prepare':return update_safety.prepare(self)
        if method=='update_abort':return update_safety.abort(self)
        if method=='storage_tick' and self.update_prepared:return {'skipped':'update prepared'}
        require(not self.update_prepared,'The update is prepared. Editing resumes if installation is cancelled.')
        r=self.repo
        if method.startswith('sync_'):
            if method=='sync_name':
                from common import atomic
                name=p['name'];require(isinstance(name,str) and 0<len(name.strip())<=100,'Invalid cloud library name.')
                meta=json.loads((r.root/'Library.json').read_text());meta['name']=name;atomic(r.root/'Library.json',canonical(meta));return library_storage.status(r)
            if method=='sync_status':return library_sync.status(r)
            if method=='sync_enable':return library_sync.enable(r,p.get('workspace'))
            if method=='sync_capture':return library_sync.capture(r)
            if method=='sync_pending':return library_sync.pending(r)
            if method=='sync_published':return library_sync.published(r,p['id'])
            if method=='sync_receive':
                result=library_sync.receive(r,p['path']);self.changed();return result
            if method=='sync_resolve':
                self.cloud_guard();result=library_sync.resolve(r,p['id'],p['version_id']);self.changed();return result
            if method=='sync_policy':
                self.cloud_permission=p;return {'ok':True}
            raise ValueError('Unknown library sync operation.')
        if method in MUTATIONS:self.cloud_guard()
        if method=='snapshot':return self.snapshot()
        if method=='storage_status':return library_storage.status(r)
        if method=='storage_configure':return library_storage.configure(r,p)
        if method=='library_open':return self.switch_library(p['path'])
        if method=='library_create':return self.switch_library(p['path'],True,p.get('name'))
        if method=='library_move':
            self.storage_idle();moved=library_storage.relocate(r,p['destination'])
            return self.switch_library(moved['path'])|moved
        if method=='library_restore':
            self.storage_idle();return library_storage.restore(p['source'],p['destination'])
        if method=='backup_verify':return library_storage.verify(p['path'],True)
        if method=='library_rename':
            self.storage_idle();name=p['name'].strip();require(0<len(name)<=100,'Enter a library name of 1–100 characters.')
            from common import atomic
            meta=json.loads((r.root/'Library.json').read_text());meta['name']=name;atomic(r.root/'Library.json',canonical(meta));self.changed();return library_storage.status(r)
        if method=='storage_tick':
            if self.runner.pump_task and not self.runner.pump_task.done():return {'skipped':'coding active'}
            return library_storage.automatic(r,notify=lambda busy:self.emit({"event":"storage_busy","busy":busy}))
        if method=='pricing_catalog':return pricing.catalog(r) or {}
        if method=='pricing_refresh':
            raw=await asyncio.to_thread(pricing.download)
            result=pricing.save_catalog(r,raw);self.changed();return result
        if method=='estimate_run':
            sync_identity.require_owner(r,p['id'])
            pricing.bind(r,p['id'],retrospective=True)
            result=pricing.save_estimate(r,p['id']);self.changed();return result or {}
        if method=='save_record':result=research.save_record(r,p['kind'],p['fields'])
        elif method=='set_person_role':result=research.set_person_role(r,p)
        elif method=='save_profile':result=research.save_profile(r,p)
        elif method=='save_relationship':result=research.save_relationship(r,p)
        elif method=='save_research_field':result=research.save_field(r,p)
        elif method=='inspect_import':return importing.preview(r,p['path'],p.get('text_options'))
        elif method=='import_transcript':result=importing.import_transcript(r,p)
        elif method=='codebook_inspect':return codebooks.inspect_prompt(Path(p['path']).read_bytes().decode('utf-8'))
        elif method=='codebook_bundled':
            dim=r.one('SELECT * FROM dimensions WHERE id=?',(p['id'],));require(dim and dim['dimension_key']=='LOC','Select Locus of Control.')
            value=codebooks.inspect_prompt((self.resources/'LOC-0.3 Master Prompt.txt').read_text());return value|{'dimension_id':dim['id'],'name':dim['name'],'editor_mode':'version'}
        elif method=='codebook_save':result=codebooks.save(r,p)
        elif method=='codebook_delete':result=codebooks.set_deleted(r,p['id'],True)
        elif method=='codebook_restore':result=codebooks.set_deleted(r,p['id'],False)
        elif method=='codebook_detail':return codebooks.detail(r,p['id'])
        elif method=='codebook_draft':result=codebook_drafts.save(r,p)
        elif method=='codebook_draft_discard':result=codebook_drafts.remove(r,p)
        elif method=='codebook_draft_publish':result=codebook_drafts.publish(r,p)
        elif method=='configuration_save':result=configurations.save(r,p)
        elif method=='configuration_archive':result=configurations.archive(r,p['id'],p.get('archived',True))
        elif method=='experiment_detail':return experiments.detail(r,p['id'])
        elif method=='experiment_export':return experiments.export(r,p)
        elif method in ('link_project_person','link_project_organization'):result=research.save_membership(r,'project_people' if method=='link_project_person' else 'project_organizations',p)
        elif method=='permit_codebook':result=research.permit(r,p['project_id'],p['codebook_version_id'])
        elif method=='queue_run':
            result=planning.freeze(r,p);self.runner.progress(result['run_id']);self.runner.queue()
        elif method=='queue_experiment':result=planning.experiments(r,p);self.runner.queue()
        elif method=='run_action':return self.runner.action(p['run_id'],p['action'])
        elif method=='results':return results.listing(r,p.get('filters'),p.get('offset',0),p.get('limit',250))
        elif method=='assignments':return results.assignments_list(r,p.get('filters',{}),p.get('offset',0),p.get('limit',250))
        elif method=='descriptives':return results.descriptives(r,p.get('filters',{}))
        elif method=='assessment_detail':return results.detail(r,p['id'])
        elif method=='task_detail':
            t=planning.task_data(r,p['id']);return {'task':t,'assessment':None,'assignments':[],'context':r.rows('SELECT c.position,b.full_text,s.label speaker_label FROM task_context c JOIN blocks b ON b.id=c.block_id JOIN speakers s ON s.id=b.speaker_id WHERE c.task_id=? ORDER BY position',(p['id'],))}
        elif method=='manual_save':
            t=planning.task_data(r,p['task_id']);run=r.one('SELECT * FROM runs WHERE id=?',(t['run_id'],));require(sync_identity.own(r,t['run_id']) or run['state'] in ['completed','completed_with_failures','cancelled'],'Wait for this run to finish on its originating Mac before revising its coding.');parent=p.get('parent_id');obj=t['expected']|{'outcome':p['outcome'],'assignments':p['assignments']}
            aid=results.accept(r,t['id'],obj,origin='revision' if parent else 'manual',parent_id=parent,author=p['author'],reason=p.get('reason'));result={'assessment_id':aid}
            results.select_first(r,t['run_id'])
            mode=r.one('SELECT execution_mode FROM runs WHERE id=?',(t['run_id'],))['execution_mode']
            if mode=='manual' and not r.one("SELECT t.id FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? AND t.status='Pending'",(t['run_id'],)):
                r.db.execute("UPDATE runs SET state='completed',finished_at=? WHERE id=?",(now(),t['run_id']));r.db.commit()
        elif method=='select_target':result=results.select_target(r,p['id'])
        elif method=='annotation':
            require(p['kind'] in ['note','flag','unflag'],'Unknown annotation type.');require(r.one('SELECT id FROM tasks WHERE id=?',(p['task_id'],)),'Unknown task.')
            with r.transaction():r.insert('annotations',id=uid(),task_id=p['task_id'],kind=p['kind'],body=p.get('body'),author=p.get('author') or 'Local user',created_at=now())
            result={'ok':True}
        elif method=='transcript_detail':
            return {'transcript':r.one('SELECT * FROM transcripts WHERE id=?',(p['id'],)),'revisions':r.rows('SELECT * FROM transcript_revisions WHERE transcript_id=? ORDER BY revision_number DESC',(p['id'],)),'blocks':r.rows('''SELECT b.*,s.label speaker_label,s.role,p.revision_number preparation_number,pr.revision_number source_revision FROM blocks b JOIN speakers s ON s.id=b.speaker_id JOIN preparations p ON p.id=b.preparation_id JOIN transcript_revisions pr ON pr.id=p.transcript_revision_id WHERE pr.transcript_id=? ORDER BY pr.revision_number DESC,p.revision_number DESC,b.sequence''',(p['id'],))}
        elif method=='run_detail':return run_inspection.detail(r,p['id'])
        elif method=='run_result_location':return run_inspection.result_location(r,p['run_id'],p['id'])
        elif method=='run_attempt_detail':return run_inspection.attempt_detail(r,p['run_id'],p['task_id'],p['id'])
        elif method=='export':return exporting.export(r,p)
        elif method=='verify_library':return library_storage.verify(r.root)
        elif method=='backup':
            self.storage_idle();return r.backup(p.get('destination'))
        elif method=='setting':
            require(p['key'] in ['codex_path','default_model','default_reasoning','default_concurrency'],'Unknown setting.');r.set_setting(p['key'],p['value']);result={'ok':True}
        elif method=='account':return await account(executable(r.setting('codex_path')),p.get('action','status'),lambda url:self.emit({'event':'auth_url','url':url}))
        else:raise ValueError('Unknown Syntax operation: '+method)
        self.changed();return result

async def main():
    parser=argparse.ArgumentParser();parser.add_argument('--library',required=True);parser.add_argument('--resources',required=True);parser.add_argument('--blank-library',action='store_true');args=parser.parse_args()
    def emit(obj):
        try:print(canonical(obj),flush=True)
        except BrokenPipeError:pass
    if (Path(args.library)/'Research.sqlite').exists():
        # Recover interrupted file application before verifying a restored replica.
        pass
    app=Application(args.library,args.resources,emit,seed_starter=not args.blank_library)
    if development.simulated():development.seed(app.repo)
    library_storage.verify(args.library)
    emit({'event':'ready'});app.runner.queue()
    async def backups():
        while True:
            await asyncio.sleep(60)
            result=await app.call('storage_tick',{})
            if 'error' in result:emit({'event':'storage_error','error':result['error']})
            elif 'path' in result:emit({'event':'storage_updated'})
    backup_task=asyncio.create_task(backups())
    while True:
        line=await asyncio.to_thread(sys.stdin.readline)
        if not line:break
        req={}
        try:
            req=json.loads(line);value=await app.call(req['method'],req.get('params') or {});emit({'id':req['id'],'result':value})
        except Exception as error:
            traceback.print_exc(file=sys.stderr);emit({'id':req.get('id'),'error':str(error)})
    backup_task.cancel()
    if app.runner.pump_task and not app.runner.pump_task.done():
        app.runner.pump_task.cancel()
        try:await app.runner.pump_task
        except asyncio.CancelledError:pass
    if not app.update_prepared:app.repo.close()
if __name__=='__main__':asyncio.run(main())
