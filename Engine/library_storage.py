"""Verified library copies, portable recovery, and retained automatic snapshots.

The service event loop is the sole writer. Copies run only after dispatch drains;
SQLite's backup API includes WAL. Staging directories are never openable libraries.
"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import json, sqlite3, shutil, os, fcntl
from common import atomic, canonical, digest, now, uid, require

BUSY_STATES="('queued','running','preflight','pausing','cancelling')"

def idle(repo):
    local=hasattr(repo,'device') and repo.one("SELECT name FROM sqlite_master WHERE name='run_ownership'")
    owner=" AND id IN (SELECT run_id FROM run_ownership WHERE device_id=?)" if local else ''
    args=(repo.device['id'],) if local else ()
    require(not repo.one(f"SELECT id FROM runs WHERE state IN {BUSY_STATES} AND execution_mode='model'"+owner,args),
            'Pause queued and active coding, and let active requests finish before managing storage.')
    owner=" AND run_id IN (SELECT run_id FROM run_ownership WHERE device_id=?)" if local else ''
    require(not repo.one("SELECT id FROM attempts WHERE state IN ('running','dispatched')"+owner,args),
            'An interrupted request needs recovery. Resume and pause its run before managing storage.')

def safe_path(root,relative):
    p=Path(relative)
    require(not p.is_absolute() and '..' not in p.parts,'Unsafe relative library path.')
    target=root/p
    require(not any(x.is_symlink() for x in [target,*target.parents] if x!=root.parent),'Library copies cannot contain symbolic links.')
    require(target.resolve().is_relative_to(root.resolve()),'Library path escapes its directory.')
    return target

class Reader:
    """Only reads; never creates files, migrations, triggers, seeds, or locks."""
    def __init__(self,root):
        self.root=Path(root).expanduser().resolve()
        require((self.root/'Library.json').is_file() and (self.root/'Research.sqlite').is_file(),
                'Choose a complete Syntax library containing Library.json and Research.sqlite.')
        self.db=sqlite3.connect((self.root/'Research.sqlite').as_uri()+'?mode=ro',uri=True)
        self.db.row_factory=sqlite3.Row
        device=os.environ.get('SYNTAX_DEVICE_ID')
        saved=self.root/'Device Identity.json'
        if not device and saved.exists():device=json.loads(saved.read_text())['id']
        if device:self.device={'id':device}
    def rows(self,sql,args=()):return [dict(x) for x in self.db.execute(sql,args).fetchall()]
    def one(self,sql,args=()):
        r=self.db.execute(sql,args).fetchone();return dict(r) if r else None
    def read_asset(self,id):
        row=self.one('SELECT * FROM assets WHERE id=?',(id,));require(row,'Missing asset record.')
        data=safe_path(self.root,row['relative_path']).read_bytes();require(digest(data)==row['sha256'],'Asset failed verification: '+id);return data
    def close(self):self.db.close()

def verify(root,check_manifest=False):
    r=Reader(root)
    try:
        errors=[];meta=json.loads((r.root/'Library.json').read_text());lib=r.one('SELECT * FROM library')
        require(meta.get('application')=='Syntax' and meta.get('library_id')==lib['id'],'Library identity does not match its database.')
        require(lib['schema_version'] in (1,2,3,4,5),'This library requires a different Syntax version.')
        require(r.one('PRAGMA integrity_check')['integrity_check']=='ok','SQLite integrity check failed.')
        require(not r.rows('PRAGMA foreign_key_check'),'Unresolved database references.')
        for a in r.rows('SELECT * FROM assets'):r.read_asset(a['id'])
        for s in r.rows('SELECT s.*,b.full_text block_text FROM sentences s JOIN blocks b ON b.id=s.block_id'):
            require(s['block_text'][s['start_character']:s['end_character']]==s['full_text'],'Invalid sentence span: '+s['id'])
        # Revalidate original successes, retaining later manual revisions separately.
        from planning import task_data
        from validation import validate
        from results import detail
        for a in r.rows("SELECT * FROM attempts WHERE kind='participant' AND state='valid'"):
            require(a['raw_response_asset_id'],'Valid attempt has no original response: '+a['id'])
            t=task_data(r,a['task_id']);obj=validate(r.read_asset(a['raw_response_asset_id']).decode('utf-8'),t['expected'],t['sentences'],[c['code_key'] for c in t['codes']],json.loads(t['assignment_order_json'] or '{"rule":"returned"}')['rule'])
            saved=r.one('SELECT id FROM assessments WHERE attempt_id=? AND task_id=?',(a['id'],a['task_id']))
            require(saved,'Valid attempt has no accepted assessment: '+a['id'])
            d=detail(r,saved['id']);returned=t['expected']|{'outcome':d['assessment']['outcome'],'assignments':[{'code':x['code_key'],'source_sentence_ids':[s['sentence_label'] for s in x['sentences']]} for x in d['assignments']]}
            require(canonical(obj)==canonical(returned),'Saved assessment differs from original response: '+a['id'])
        for assessment in r.rows('SELECT id,task_id FROM assessments'):
            d=detail(r,assessment['id']);t=d['task']
            require(all(s['block_id']==t['block_id'] for x in d['assignments'] for s in x['sentences']),'Assessment evidence belongs to another response block.')
            obj=t['expected']|{'outcome':d['assessment']['outcome'],'assignments':[{'code':x['code_key'],'source_sentence_ids':[s['sentence_label'] for s in x['sentences']]} for x in d['assignments']]}
            validate(canonical(obj),t['expected'],t['sentences'],[c['code_key'] for c in t['codes']],json.loads(t['assignment_order_json'] or '{"rule":"returned"}')['rule'])
        for t in r.rows('SELECT t.*,rt.run_id FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE t.complete_request_asset_id IS NOT NULL'):
            request=r.read_asset(t['complete_request_asset_id']);require(digest(request)==t['request_sha256'],'Saved request hash changed.')
            path=safe_path(r.root,f"Runs/{t['run_id']}/Targets/{t['run_target_id']}/Complete Requests/{t['input_order']:05d}.txt")
            require(path.is_file() and path.read_bytes()==request,'Saved request file differs: '+t['id'])
        from library_sync import verify_journal
        verify_journal(r)
        if r.one("SELECT name FROM sqlite_master WHERE name='run_ownership'"):
            require(not r.one('SELECT r.id FROM runs r LEFT JOIN run_ownership o ON o.run_id=r.id WHERE o.run_id IS NULL'),'A run has no originating Mac.')
        if check_manifest:
            manifest=json.loads((r.root/'Backup Manifest.json').read_text())
            require(manifest.get('version') in (1,2) and isinstance(manifest.get('files'),dict),'Unsupported backup manifest.')
            for name,h in manifest['files'].items():
                p=safe_path(r.root,name);require(p.is_file() and digest(p.read_bytes())==h,'Backup file failed verification: '+name)
            actual={str(p.relative_to(r.root)) for p in r.root.rglob('*') if p.is_file() and p.name not in ['Backup Manifest.json','.writer.lock']}
            require(actual==set(manifest['files']),'Backup contains missing or unexpected files.')
        return {'ok':True,'errors':errors,'library_id':lib['id'],'schema_version':lib['schema_version'],'assets':r.one('SELECT count(*) n FROM assets')['n']}
    finally:r.close()

def content_files(root):
    for name in ['Assets','Runs','Execution Profiles','Workspace Sync']:
        directory=root/name
        require(not directory.is_symlink(),'Library copies cannot contain symbolic links.')
        if directory.exists():
            for p in sorted(directory.rglob('*')):
                require(not p.is_symlink(),'Library copies cannot contain symbolic links.')
                if p.is_file() and (name!='Workspace Sync' or p.relative_to(directory).parts[0] in {'Blobs','Packets'}):yield p
    require(not (root/'Library.json').is_symlink(),'Library copies cannot contain symbolic links.')
    yield root/'Library.json'
    if (root/'Device Identity.json').is_file():yield root/'Device Identity.json'

def fingerprint(repo):
    # Logical database contents avoid WAL/checkpoint byte changes being mistaken
    # for research edits. Include run artifacts, including unreferenced recovery files.
    state={}
    for row in repo.rows("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        name=row['name'];state[name]=sorted(canonical(x) for x in repo.rows('SELECT * FROM "'+name.replace('"','""')+'"'))
    files={str(p.relative_to(repo.root)):digest(p.read_bytes()) for p in content_files(repo.root)}
    return digest(canonical({'tables':state,'files':files}))

def copy_snapshot(repo,destination,kind='manual',stamp=None):
    idle(repo);target=Path(destination).expanduser().resolve()
    require(target!=repo.root and not repo.root.is_relative_to(target),'The destination must be a new directory outside the active library or within its Backups folder.')
    require(not target.is_relative_to(repo.root) or target.is_relative_to(repo.root/'Backups'),'Choose a destination outside the active library.')
    require(not target.exists(),'Choose a new location; an existing library or backup will never be overwritten.')
    target.parent.mkdir(parents=True,exist_ok=True)
    staging=target.with_name('.'+target.name+'.incomplete-'+uid());staging.mkdir()
    journal=target.parent/('.Syntax-transfer-'+uid()+'.json')
    atomic(journal,canonical({'state':'copying','source':str(repo.root),'destination':str(target),'staging':str(staging),'started_at':now()}))
    try:
        db=sqlite3.connect(staging/'Research.sqlite')
        try:
            repo.db.backup(db);db.execute('PRAGMA journal_mode=DELETE')
        finally:db.close()
        for p in content_files(repo.root):
            relative=p.relative_to(repo.root);out=staging/relative;out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,out)
            with out.open('rb') as saved:os.fsync(saved.fileno())
            require(digest(out.read_bytes())==digest(p.read_bytes()),'Copy verification failed: '+str(relative))
        if (repo.root/'Storage State.json').exists():
            atomic(staging/'Storage State.json', (repo.root/'Storage State.json').read_bytes())
        files={str(p.relative_to(staging)):digest(p.read_bytes()) for p in staging.rglob('*') if p.is_file()}
        manifest={'version':2,'kind':kind,'created_at':stamp or now(),'source':str(repo.root),'library_id':repo.one('SELECT id FROM library')['id'],'schema_version':repo.one('SELECT schema_version FROM library')['schema_version'],'fingerprint':fingerprint(repo),'engine_files':{p.name:digest(p.read_bytes()) for p in Path(__file__).parent.glob('*.py')},'files':files}
        atomic(staging/'Backup Manifest.json',canonical(manifest));verify(staging,True)
        # No replace: rename is preceded by an exclusive destination reservation.
        target.mkdir();os.rename(staging,target)
        fd=os.open(target.parent,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        atomic(journal,canonical({'state':'verified','source':str(repo.root),'destination':str(target),'finished_at':now(),'original_retained':True}))
        return {'path':str(target),'files':len(files),'manifest':manifest}
    except BaseException as error:
        atomic(journal,canonical({'state':'failed','source':str(repo.root),'destination':str(target),'staging':str(staging),'error':str(error),'original_retained':True}))
        raise

def state(repo):
    path=repo.root/'Storage State.json'
    value=json.loads(path.read_text()) if path.exists() else {}
    return {'automatic_enabled':True,'backup_destination':'',**value}

def save_state(repo,value):atomic(repo.root/'Storage State.json',canonical(value))

def backup_root(repo,value=None):
    value=value or state(repo);base=value.get('backup_destination')
    if not base:return repo.root/'Backups'
    base=Path(base).expanduser().resolve();require(base.is_dir(),'The backup destination is unavailable. Reconnect it or choose another folder in Storage.')
    require(not base.is_relative_to(repo.root),'Choose an external backup folder outside the active library.')
    return base/'Syntax Backups'/repo.one('SELECT id FROM library')['id']

def history(repo):
    roots=[repo.root/'Backups'];s=state(repo)
    roots.extend(Path(p) for p in s.get('additional_backup_roots',[]) if Path(p) not in roots)
    try:
        root=backup_root(repo,s)
        if root not in roots:roots.append(root)
    except ValueError:pass
    items=[]
    for root in roots:
        if not root.exists():continue
        for p in root.iterdir():
            if p.name.startswith('.') or not p.is_dir():continue
            try:
                m=json.loads((p/'Backup Manifest.json').read_text())
                if m.get('library_id',repo.one('SELECT id FROM library')['id'])!=repo.one('SELECT id FROM library')['id']:continue
                items.append({'id':str(p),'path':str(p),'created_at':m['created_at'],'kind':m.get('kind','manual'),'files':len(m['files'])})
            except (OSError,ValueError,KeyError):continue
    return sorted(items,key=lambda x:x['created_at'],reverse=True)

def retain(repo):
    # Retention applies only to the current destination. Historical destinations
    # remain accessible without pruning copies the user deliberately moved away from.
    current_root=backup_root(repo)
    automatic=[x for x in history(repo) if x['kind']=='automatic' and Path(x['path']).parent==current_root];days=set();weeks=set();keep=set()
    for x in automatic:
        dt=datetime.fromisoformat(x['created_at'].replace('Z','+00:00'));day=dt.date()
        if day not in days and len(days)<7:days.add(day);keep.add(x['path'])
    daily_weeks={datetime.fromisoformat(x['created_at'].replace('Z','+00:00')).isocalendar()[:2] for x in automatic if x['path'] in keep}
    for x in automatic:
        week=datetime.fromisoformat(x['created_at'].replace('Z','+00:00')).isocalendar()[:2]
        if week not in daily_weeks and week not in weeks and len(weeks)<4:weeks.add(week);keep.add(x['path'])
    for x in automatic:
        if x['path'] not in keep:
            # Verify a retained replacement before removing any older snapshot.
            if not keep:return
            verify(next(iter(keep)),True)
            shutil.rmtree(x['path'])

def backup(repo,destination=None,kind='manual',stamp=None):
    stamp=stamp or now();s=state(repo)
    target=destination or backup_root(repo,s)/(kind+'-'+stamp.replace(':','-')+'-'+uid()[:8])
    result=copy_snapshot(repo,target,kind,stamp)
    s.update(last_backup_at=stamp,last_backup_path=result['path'],last_error=None)
    if kind=='automatic':s.update(last_automatic_at=stamp,last_fingerprint=result['manifest']['fingerprint'])
    save_state(repo,s)
    if kind=='automatic':retain(repo)
    return {'path':result['path'],'files':result['files']}

def automatic(repo,at=None,notify=lambda value:None):
    s=state(repo);current=at or datetime.now(timezone.utc)
    if not s['automatic_enabled']:return {'skipped':'disabled'}
    if s.get('last_automatic_at') and current-datetime.fromisoformat(s['last_automatic_at'].replace('Z','+00:00'))<timedelta(days=1):return {'skipped':'not due'}
    try:
        idle(repo)
        if fingerprint(repo)==s.get('last_fingerprint'):return {'skipped':'unchanged'}
        notify(True)
        try:return backup(repo,kind='automatic',stamp=current.isoformat(timespec='milliseconds').replace('+00:00','Z'))
        finally:notify(False)
    except Exception as e:
        # Queued/active work postpones backups without presenting an error.
        if 'Pause queued' in str(e) or 'interrupted request needs recovery' in str(e):return {'skipped':'coding active'}
        s['last_error']=str(e);s['last_error_at']=now();save_state(repo,s);return {'error':str(e)}

def status(repo):
    s=state(repo)
    return s|{'library_path':str(repo.root),'library_id':repo.one('SELECT id FROM library')['id'],'name':json.loads((repo.root/'Library.json').read_text()).get('name',repo.root.stem),'backups':history(repo),'retention':'7 daily and 4 weekly snapshots; manual and migration backups are retained.'}

def configure(repo,p):
    idle(repo);s=state(repo)
    if 'automatic_enabled' in p:
        require(isinstance(p['automatic_enabled'],bool),'Invalid automatic backup setting.');s['automatic_enabled']=p['automatic_enabled']
    if 'backup_destination' in p:
        value=p['backup_destination']
        require(isinstance(value,str),'Invalid backup destination.')
        if value:
            base=Path(value).expanduser().resolve();require(base.is_dir() and not base.is_relative_to(repo.root),'Choose an existing folder outside the active library.')
            require(os.access(base,os.W_OK),'The backup folder is not writable.')
        try:previous=str(backup_root(repo,s))
        except ValueError:previous=None
        if previous and previous not in s.get('additional_backup_roots',[]):s['additional_backup_roots']=s.get('additional_backup_roots',[])+[previous]
        s['backup_destination']=str(base) if value else '';s['last_error']=None
    save_state(repo,s);return status(repo)

def relocate(repo,destination):
    idle(repo)
    # Frozen CLI environment paths must never be rewritten by a storage move.
    require(not repo.one("SELECT r.id FROM runs r JOIN run_targets rt ON rt.run_id=r.id JOIN tasks t ON t.run_target_id=rt.id WHERE r.execution_mode='model' AND t.status IN ('Pending','Running')"),
            'This library has unfinished model runs with a frozen working-directory path. Finish them before moving; backups remain available.')
    result=copy_snapshot(repo,destination,'relocation')
    Path(result['path'],'Backup Manifest.json').unlink()
    # Backup preferences follow the library, but old snapshot locations stay intact.
    save_state_at=Path(result['path'])/'Storage State.json'
    original_state=state(repo)
    atomic(save_state_at,canonical(original_state|{'relocated_from':str(repo.root),'relocated_at':now(),'additional_backup_roots':list(dict.fromkeys(original_state.get('additional_backup_roots',[])+[str(repo.root/'Backups')]))}))
    return {'path':result['path'],'original_path':str(repo.root),'original_retained':True}

def restore(source,destination):
    source=Path(source).expanduser().resolve();verify(source,True)
    target=Path(destination).expanduser().resolve()
    require(not target.exists() and not target.is_relative_to(source) and not source.is_relative_to(target),'Restore into a new directory outside the backup.')
    target.parent.mkdir(parents=True,exist_ok=True)
    lock=(source/'.writer.lock').open('rb') if (source/'.writer.lock').exists() else None
    try:
        if lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('This backup is open in another process; close it before restoring.')
        verify(source,True)
        reader=Reader(source)
        try:result=copy_snapshot(reader,target,'restore')
        finally:reader.close()
        Path(result['path'],'Backup Manifest.json').unlink()
        atomic(target/'Storage State.json',canonical({'automatic_enabled':True,'backup_destination':'','restored_from':str(source),'restored_at':now()}))
        return {'path':str(target),'original_retained':True}
    finally:
        if lock:lock.close()
