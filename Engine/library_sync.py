"""Lossless record revision graph and content-addressed files; no network or SQL-file sync.

One service event loop owns capture/apply. Immutable operations retain every alternative;
resolution creates a descendant of ALL observed alternatives. Remote execution is impossible.
"""
from pathlib import Path
import json, sqlite3, re
from common import atomic,canonical,digest,uid,now,require,strict_json
from library_storage import safe_path

PROTOCOL=1
CHUNK=8*1024*1024
EXCLUDED={'library','settings','sqlite_sequence','events','exports'}
IMMUTABLE={'assets','transcript_revisions','speakers','passages','preparations','blocks','block_sources','sentences','prepared_inputs','codebook_versions','codes','prompt_versions','configurations','configuration_preset_versions','experiment_condition_configurations','run_targets','assessments','assignments','assignment_sentences','pricing_catalogs','run_pricing','cost_estimates','run_ownership','import_receipts','transcript_source_links','annotations','exports'}
OWNER_TABLES={'runs','tasks','attempts','task_context','run_targets','run_pricing','cost_estimates'}

def valid_hash(h):return isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h) is not None

def directory(r):return r.root/'Workspace Sync'

def setting(r,key,default=None):
    row=r.one('SELECT value_json FROM sync_state WHERE key=?',(key,))
    return json.loads(row['value_json']) if row else default

def put(r,key,value):r.db.execute('INSERT OR REPLACE INTO sync_state VALUES (?,?)',(key,canonical(value)))

def tables(r):return [x['name'] for x in r.rows("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name") if x['name'] not in EXCLUDED and not x['name'].startswith('sync_')]

def columns(r,t):return r.rows('PRAGMA table_info("'+t+'")')

def key_columns(r,t):return [x['name'] for x in sorted(columns(r,t),key=lambda x:x['pk']) if x['pk']]

def row_key(r,t,row):return canonical([row[k] for k in key_columns(r,t)])

def where(r,t,key):
    keys=key_columns(r,t);values=strict_json(key);require(isinstance(values,list) and len(keys)==len(values),'Invalid sync record identity.')
    return ' AND '.join('"'+k+'"=?' for k in keys),values

def get(r,t,key):
    if t=='@files':return file_value(r,key)
    if t=='@events':
        row=r.one('SELECT e.* FROM events e JOIN sync_event_ids s ON s.sequence=e.sequence WHERE s.global_id=?',(key,))
        if row:row.pop('sequence')
        return row
    clause,args=where(r,t,key);return r.one('SELECT * FROM "'+t+'" WHERE '+clause,args)

def allowed_file(name):
    p=Path(name)
    if p.is_absolute() or '..' in p.parts:return False
    if len(p.parts)==4 and p.parts[:2]==('Assets','sha256'):
        return valid_hash(p.name) and p.parts[2]==p.name[:2]
    if len(p.parts)<3 or p.parts[0]!='Runs' or not re.fullmatch('[0-9a-f-]{36}',p.parts[1]):return False
    if any(x in {'tmp','state','logs','.DS_Store'} or x.startswith('.') for x in p.parts):return False
    if len(p.parts)==3:return p.suffix in {'.json','.jsonl'}
    if p.parts[2]=='Cost Estimates':return len(p.parts)==4 and p.suffix=='.json'
    if p.parts[2]=='Engine Snapshot':return p.suffix in {'.py','.sql','.json','.md'}
    if p.parts[2]=='Targets':return p.suffix in {'.txt','.json','.jsonl','.xlsx','.csv'}
    if p.parts[2] in {'Attempts','Smoke Tests'}:return len(p.parts)==5 and p.name in {'Final.txt','Events.jsonl','Diagnostics.txt','Execution.json','Attempt.json'}
    return False

def blob(r,data):
    h=digest(data);path=safe_path(r.root,'Workspace Sync/Blobs/'+h)
    if path.exists():require(digest(path.read_bytes())==h,'A retained sync chunk changed.')
    else:atomic(path,data)
    return h

def file_value(r,name):
    require(allowed_file(name),'File is outside synchronized research content.')
    path=safe_path(r.root,name)
    if not path.exists():return None
    before=path.stat();data=path.read_bytes();after=path.stat()
    require((before.st_mtime_ns,before.st_size)==(after.st_mtime_ns,after.st_size),'A run file changed during capture. Sync will retry.')
    return {'sha256':digest(data),'bytes':len(data),'chunks':[blob(r,data[i:i+CHUNK]) for i in range(0,len(data),CHUNK)]}

def bytes_for(r,value):
    require(isinstance(value,dict) and set(value)=={'sha256','bytes','chunks'} and valid_hash(value['sha256']) and isinstance(value['bytes'],int) and value['bytes']>=0 and isinstance(value['chunks'],list) and len(value['chunks'])<=100000,'Invalid sync file manifest.')
    pieces=[];size=0
    for h in value['chunks']:
        require(valid_hash(h),'Invalid chunk identity.');data=safe_path(r.root,'Workspace Sync/Blobs/'+h).read_bytes();require(digest(data)==h and len(data)<=CHUNK,'Downloaded chunk failed verification.');pieces.append(data);size+=len(data)
        require(size<=value['bytes'],'Oversized sync file.')
    data=b''.join(pieces);require(size==value['bytes'] and digest(data)==value['sha256'],'Downloaded file failed verification.');return data

def current(r):
    values={};asset_ids=set()
    for table in tables(r):
        if table=='assets':continue
        for fk in r.rows('PRAGMA foreign_key_list("'+table+'")'):
            if fk['table']=='assets':asset_ids.update(x['value'] for x in r.rows('SELECT DISTINCT "'+fk['from']+'" value FROM "'+table+'" WHERE "'+fk['from']+'" IS NOT NULL'))
        for row in r.rows('SELECT * FROM "'+table+'"'):values[(table,row_key(r,table,row))]=row
    for old in r.rows("SELECT row_key FROM sync_baseline WHERE table_name='assets'"):asset_ids.add(strict_json(old['row_key'])[0])
    for row in r.rows('SELECT * FROM assets'):
        if row['id'] in asset_ids:values[('assets',row_key(r,'assets',row))]=row
    for row in r.rows('SELECT * FROM events ORDER BY sequence'):
        seq=row.pop('sequence');known=r.one('SELECT global_id FROM sync_event_ids WHERE sequence=?',(seq,))
        eid=known['global_id'] if known else r.device['id']+':'+str(seq)
        if not known:r.db.execute('INSERT INTO sync_event_ids VALUES (?,?)',(seq,eid))
        values[('@events',eid)]=row
    for folder in ['Assets/sha256','Runs']:
        for path in sorted((r.root/folder).rglob('*')):
            if path.is_file():
                name=path.relative_to(r.root).as_posix()
                if allowed_file(name) and (folder!='Assets/sha256' or path.name in asset_ids):values[('@files',name)]=file_value(r,name)
    return values

def heads(r,t,key):return [x['version_id'] for x in r.rows('SELECT version_id FROM sync_record_heads WHERE table_name=? AND row_key=? ORDER BY version_id',(t,key))]

def version(r,id):
    v=r.one('SELECT * FROM sync_versions WHERE id=?',(id,));require(v,'Missing earlier sync revision.');return v

def ancestors(r,id):
    found=set();stack=[id]
    while stack:
        id=stack.pop()
        if id in found:continue
        found.add(id);stack.extend(json.loads(version(r,id)['parents_json']))
    return found

def current_value(t,value):
    if t=='people' and isinstance(value,dict):return dict(value,role=value.get('role'))
    return value

def equivalent(t,a,b):
    a,b=current_value(t,a),current_value(t,b)
    if t=='assets' and a and b:return {k:v for k,v in a.items() if k!='created_at'}=={k:v for k,v in b.items() if k!='created_at'}
    return a==b

def merged(r,t,key):
    ids=heads(r,t,key);values=[current_value(t,json.loads(version(r,v)['value_json'])) for v in ids]
    if not values:return None,None
    if all(equivalent(t,values[0],v) for v in values):return values[0],None
    if t in IMMUTABLE or t in {'@events','@files'}:return None,{'reason':'Different immutable contents' if t in IMMUTABLE or t=='@events' else 'Different saved files'}
    shared=set.intersection(*(ancestors(r,id) for id in ids))
    # A common ancestor nearest to all heads is the three-way merge base.
    candidates=[id for id in shared if not any(id!=other and id in ancestors(r,other) for other in shared)]
    bases=[current_value(t,json.loads(version(r,v)['value_json'])) for v in candidates]
    base=bases[0] if bases and all(bases[0]==v for v in bases) else None
    if base is None or any(v is None for v in values):return None,{'reason':'Concurrent creation or removal'}
    output={};conflicts=[]
    for column in base:
        changes=[v[column] for v in values if v[column]!=base[column]]
        unique={canonical(v) for v in changes}
        if len(unique)>1 and column!='updated_at':conflicts.append(column)
        output[column]=max(changes) if column=='updated_at' and changes else changes[0] if changes else base[column]
    if conflicts:return None,{'reason':'Overlapping edits','fields':conflicts}
    return output,None

def check_operation(r,op,author):
    require(isinstance(op,dict) and set(op)=={'id','table','key','value','parents'},'Invalid sync operation.')
    require(re.fullmatch('[0-9a-f-]{36}',op['id']) and isinstance(op['key'],str) and isinstance(op['parents'],list) and len(op['parents'])==len(set(op['parents'])),'Invalid sync revision identity.')
    t=op['table'];require(t in tables(r) or t in {'@events','@files'},'Unknown synchronized table.')
    value=op['value']
    if t=='@files':
        require(allowed_file(op['key']) and value is not None,'Invalid synchronized file path or removal.');bytes_for(r,value)
        p=Path(op['key'])
        if p.parts[0]=='Assets':require(p.name==value['sha256'],'Asset bytes differ from their identity.')
    elif t=='@events':require(value is not None and set(value)=={'run_id','attempt_id','kind','occurred_at','payload_json'},'Invalid event revision.')
    else:
        where(r,t,op['key'])
        if value is not None:
            value=current_value(t,value)
            require(isinstance(value,dict) and set(value)=={c['name'] for c in columns(r,t)} and row_key(r,t,value)==op['key'],'Record fields or identity do not match this Syntax version.')
            if t=='people':require(value['role'] in (None,'participant','guide'),'Invalid person role in synchronized record.')
        if t in IMMUTABLE:require(value is not None,'Frozen research records cannot be removed.')
    for parent in op['parents']:
        old=version(r,parent);require(old['table_name']==t and old['row_key']==op['key'],'A revision references a different record.')
    if t in IMMUTABLE and op['parents']:
        require(all(equivalent(t,json.loads(version(r,p)['value_json']),value) for p in op['parents']),'Frozen research records cannot change.')

def owner_for(r,op,operations):
    t=op['table'];v=op['value'];rid=None
    if t=='run_ownership':return v['device_id']
    if t=='runs':rid=(v or strict_json(op['key']))['id'] if v else strict_json(op['key'])[0]
    elif t in {'attempts','run_targets','run_pricing','cost_estimates'} and v:rid=v['run_id']
    elif t=='tasks' and v:
        target=next((o['value'] for o in operations if o['table']=='run_targets' and o['value'] and o['value']['id']==v['run_target_id']),None) or r.one('SELECT * FROM run_targets WHERE id=?',(v['run_target_id'],))
        if target:rid=target['run_id']
    elif t=='@files' and op['key'].startswith('Runs/'):rid=Path(op['key']).parts[1]
    if rid:
        owner=next((o['value'] for o in operations if o['table']=='run_ownership' and o['value'] and o['value']['run_id']==rid),None) or r.one('SELECT * FROM run_ownership WHERE run_id=?',(rid,))
        require(owner,'A synchronized run has no originating Mac.');return owner['device_id']
    return None

def record_packet(r,ops):
    if not ops:return None
    parents=[x['id'] for x in r.rows('SELECT id FROM sync_heads ORDER BY id')]
    files=[op['value'] for op in ops if op['table']=='@files']
    packet={'format':PROTOCOL,'schema':5,'workspace':r.one('SELECT id FROM library')['id'],'author':r.device['id'],'device_name':r.device['name'],'created_at':now(),'parents':parents,'operations':ops,'files':files}
    raw=canonical(packet);id=digest(raw);atomic(directory(r)/'Packets'/f'{id}.json',raw)
    with r.transaction():
        r.insert('sync_packets',id=id,state='outbox',created_at=packet['created_at'])
        register(r,id,packet)
    return id

def register(r,id,packet):
    for op in packet['operations']:
        r.insert('sync_versions',id=op['id'],packet_id=id,table_name=op['table'],row_key=op['key'],value_json=canonical(op['value']),parents_json=canonical(op['parents']),author_device_id=packet['author'])
        for parent in op['parents']:r.db.execute('DELETE FROM sync_record_heads WHERE version_id=?',(parent,))
        r.db.execute('INSERT INTO sync_record_heads VALUES (?,?,?)',(op['table'],op['key'],op['id']))
    for parent in packet['parents']:r.db.execute('DELETE FROM sync_heads WHERE id=?',(parent,))
    r.db.execute('INSERT OR IGNORE INTO sync_heads VALUES (?)',(id,))

def capture(r):
    if not setting(r,'enabled',False):return status(r)
    require(not setting(r,'apply_error'),'Resolve the incoming library error before capturing more changes.')
    values=current(r);baseline={(x['table_name'],x['row_key']):json.loads(x['value_json']) for x in r.rows('SELECT * FROM sync_baseline')};ops=[]
    for t,key in sorted(values.keys()|baseline.keys()):
        v=values.get((t,key));base=baseline.get((t,key))
        if equivalent(t,v,base):continue
        require(not (v is None and (t in IMMUTABLE or t in {'@events','@files'})),'Research history or saved files were removed. Sync stopped; restore them before continuing.')
        ops.append({'id':uid(),'table':t,'key':key,'value':v,'parents':heads(r,t,key)})
    id=record_packet(r,ops)
    with r.transaction():
        for t,key in values.keys()|baseline.keys():
            r.db.execute('INSERT OR REPLACE INTO sync_baseline VALUES (?,?,?)',(t,key,canonical(values.get((t,key)))))
    return status(r)|{'captured_packet':id}

def pending(r):
    out=[]
    for row in r.rows("SELECT id FROM sync_packets WHERE state='outbox' ORDER BY created_at,id"):
        path=directory(r)/'Packets'/f"{row['id']}.json";packet=strict_json(path.read_text());require(digest(path.read_bytes())==row['id'],'Saved sync packet changed.')
        hashes=sorted({h for f in packet['files'] for h in f['chunks']})
        out.append({'id':row['id'],'path':str(path),'blobs':[{'id':h,'path':str(directory(r)/'Blobs'/h)} for h in hashes]})
    return {'packets':out}

def published(r,id):
    require(r.one("SELECT id FROM sync_packets WHERE id=? AND state IN ('outbox','published')",(id,)),'Unknown outgoing snapshot.')
    r.db.execute("UPDATE sync_packets SET state='published' WHERE id=?",(id,));r.db.commit();return status(r)

def receive(r,path):
    if not setting(r,'apply_error'):capture(r)
    source=Path(path).resolve();require(source.is_relative_to(directory(r).resolve()) and not source.is_symlink(),'Incoming file must be in this library’s sync staging folder.')
    raw=source.read_bytes();require(len(raw)<=256*1024*1024,'Oversized sync packet.');p=strict_json(raw);id=digest(raw)
    require(set(p)=={'format','schema','workspace','author','device_name','created_at','parents','operations','files'} and p['format']==1 and p['schema'] in (4,5) and p['workspace']==r.one('SELECT id FROM library')['id'],'Unsupported format or different library identity.')
    require(isinstance(p['author'],str) and re.fullmatch('[0-9a-f-]{36}',p['author']) and isinstance(p['operations'],list) and 0<len(p['operations'])<=1000000 and isinstance(p['parents'],list) and all(valid_hash(h) for h in p['parents']),'Invalid sync packet.')
    require(len(p['parents'])==len(set(p['parents'])) and len({o['id'] for o in p['operations']})==len(p['operations']) and len({(o['table'],o['key']) for o in p['operations']})==len(p['operations']),'Repeated sync identities.')
    require(p['files']==[op['value'] for op in p['operations'] if op['table']=='@files'],'File manifest differs from its operations.')
    if not r.one('SELECT id FROM sync_packets WHERE id=?',(id,)):
        atomic(directory(r)/'Packets'/f'{id}.json',raw)
        with r.transaction():r.insert('sync_packets',id=id,state='pending',created_at=p['created_at'])
    accept_pending(r)
    with r.transaction():put(r,'last_received_at',now())
    return status(r)

def accept_pending(r):
    progressed=True
    while progressed:
        progressed=False
        for item in r.rows("SELECT * FROM sync_packets WHERE state='pending' ORDER BY created_at,id"):
            p=strict_json((directory(r)/'Packets'/f"{item['id']}.json").read_text())
            if any(not r.one("SELECT id FROM sync_packets WHERE id=? AND state<>'pending'",(h,)) for h in p['parents']):continue
            try:
                with r.transaction():
                    for op in p['operations']:
                        check_operation(r,op,p['author'])
                        owner=owner_for(r,op,p['operations'])
                        # Manual/revised assessment selections may be edited by any member,
                        # but a model task's execution state belongs to the originating Mac.
                        if owner and op['table']!='tasks':require(owner==p['author'],'Another Mac attempted to change a run’s execution history.')
                        if owner and op['table']=='tasks' and owner!=p['author']:
                            existing=get(r,'tasks',op['key']);require(existing==op['value'],'Another Mac attempted to change a run task.')
                    register(r,item['id'],p);r.db.execute("UPDATE sync_packets SET state='applied',error=NULL WHERE id=?",(item['id'],))
                progressed=True
            except (ValueError,sqlite3.IntegrityError) as error:
                r.db.execute('UPDATE sync_packets SET error=? WHERE id=?',(str(error),item['id']));r.db.commit()
    materialize(r)

def file_apply(r,name,value):
    path=safe_path(r.root,name)
    if value is None:
        if path.exists():path.unlink()
    else:atomic(path,bytes_for(r,value))

def recover_files(r):
    journal=directory(r)/'Apply.json'
    if not journal.exists():return
    job=strict_json(journal.read_text());committed=setting(r,'apply_id')==job['id']
    for f in job['files']:file_apply(r,f['name'],f['after'] if committed else f['before'])
    journal.unlink()

def write_row(r,t,key,value):
    old=get(r,t,key)
    if equivalent(t,old,value):return
    if t=='@events':
        require(old is None and value is not None,'Event history is immutable.')
        r.insert('events',**value);seq=r.db.execute('SELECT last_insert_rowid()').fetchone()[0];r.db.execute('INSERT INTO sync_event_ids VALUES (?,?)',(seq,key));return
    clause,args=where(r,t,key)
    if value is None:r.db.execute('DELETE FROM "'+t+'" WHERE '+clause,args)
    elif old is None:r.db.execute('INSERT INTO "'+t+'" ('+','.join('"'+c+'"' for c in value)+') VALUES ('+','.join('?' for c in value)+')',tuple(value.values()))
    else:
        require(t not in IMMUTABLE,'Frozen research records cannot change.')
        r.db.execute('UPDATE "'+t+'" SET '+','.join('"'+c+'"=?' for c in value)+' WHERE '+clause,(*value.values(),*args))

def materialize(r):
    changes=[];conflicts=[]
    for item in r.rows('SELECT DISTINCT table_name,row_key FROM sync_record_heads ORDER BY table_name,row_key'):
        t,key=item['table_name'],item['row_key'];value,error=merged(r,t,key)
        if error:
            versions=[version(r,v) for v in heads(r,t,key)]
            conflicts.append({'id':digest(t+'\n'+key),'table':t,'key':key,'reason':error['reason'],'fields':error.get('fields',[]),'current':get(r,t,key),'alternatives':[{'id':v['id'],'device':strict_json((directory(r)/'Packets'/f"{v['packet_id']}.json").read_text())['device_name'],'value':json.loads(v['value_json'])} for v in versions]})
        elif not equivalent(t,get(r,t,key),value):changes.append((t,key,value))
    job={'id':uid(),'files':[{'name':k,'before':file_value(r,k),'after':v} for t,k,v in changes if t=='@files']}
    atomic(directory(r)/'Apply.json',canonical(job))
    try:
        with r.transaction():
            r.db.execute('PRAGMA defer_foreign_keys=ON')
            # Assets and files are installed before the referencing transaction commits.
            for f in job['files']:file_apply(r,f['name'],f['after'])
            for t,key,value in changes:
                if t!='@files':write_row(r,t,key,value)
            require(not r.rows('PRAGMA foreign_key_check'),'Incoming records have unresolved relationships; retained for recovery.')
            for s in r.rows('SELECT s.*,b.full_text block_text FROM sentences s JOIN blocks b ON b.id=s.block_id'):
                require(s['block_text'][s['start_character']:s['end_character']]==s['full_text'],'Incoming sentence evidence does not match its source span.')
            require(not r.one('SELECT p.task_id FROM task_selections p JOIN assessments a ON a.id=p.assessment_id WHERE a.task_id<>p.task_id'),'An incoming assessment selection belongs to another task.')
            require(not r.one('SELECT r.id FROM runs r LEFT JOIN run_ownership o ON o.run_id=r.id WHERE o.run_id IS NULL'),'A synchronized run is missing its originating Mac.')
            require(not r.one('SELECT pick.run_target_id FROM result_selections pick JOIN run_targets rt ON rt.id=pick.run_target_id JOIN runs run ON run.id=rt.run_id JOIN preparations p ON p.id=rt.preparation_id JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id WHERE pick.dimension_id<>rt.dimension_id OR pick.project_id<>run.project_id OR pick.transcript_id<>tr.transcript_id'),'An incoming result selection has inconsistent research identities.')
            require(not r.one('SELECT a.id FROM assignment_sentences evidence JOIN assignments x ON x.id=evidence.assignment_id JOIN assessments a ON a.id=x.assessment_id JOIN tasks t ON t.id=a.task_id JOIN sentences s ON s.id=evidence.sentence_id WHERE s.block_id<>t.block_id'),'Incoming evidence belongs to another focal response.')
            # Evidence semantics are validated without a model before becoming available.
            from validation import validate
            from results import detail
            for t,key,value in changes:
                if t=='assessments' and value:
                    d=detail(r,value['id']);task=d['task'];obj=task['expected']|{'outcome':d['assessment']['outcome'],'assignments':[{'code':a['code_key'],'source_sentence_ids':[s['sentence_label'] for s in a['sentences']]} for a in d['assignments']]}
                    validate(canonical(obj),task['expected'],task['sentences'],[c['code_key'] for c in task['codes']],json.loads(task['assignment_order_json'] or '{"rule":"returned"}')['rule'])
            # Original model responses must agree with their accepted assessments.
            from planning import task_data
            for t,key,value in changes:
                if t=='assessments' and value and value['origin']=='model':
                    d=detail(r,value['id']);task=d['task'];attempt=r.one('SELECT * FROM attempts WHERE id=?',(value['attempt_id'],))
                    require(attempt and attempt['raw_response_asset_id'],'Model assessment has no original response.')
                    returned=validate(r.read_asset(attempt['raw_response_asset_id']).decode('utf-8'),task['expected'],task['sentences'],[c['code_key'] for c in task['codes']],json.loads(task['assignment_order_json'] or '{"rule":"returned"}')['rule'])
                    saved=task['expected']|{'outcome':value['outcome'],'assignments':[{'code':a['code_key'],'source_sentence_ids':[s['sentence_label'] for s in a['sentences']]} for a in d['assignments']]}
                    require(returned==saved,'An incoming assessment differs from its original model response.')
            for t,key,value in changes:r.db.execute('INSERT OR REPLACE INTO sync_baseline VALUES (?,?,?)',(t,key,canonical(value)))
            put(r,'conflicts',conflicts);put(r,'apply_id',job['id']);put(r,'apply_error',None)
        recover_files(r)
    except BaseException as error:
        recover_files(r)
        with r.transaction():put(r,'apply_error',str(error));put(r,'conflicts',conflicts)
        raise

def resolve(r,conflict_id,version_id):
    conflict=next((c for c in setting(r,'conflicts',[]) if c['id']==conflict_id),None);require(conflict,'This conflict changed. Refresh it before choosing.')
    require(set(heads(r,conflict['table'],conflict['key']))=={a['id'] for a in conflict['alternatives']},'A newer alternative arrived. Review it before choosing.')
    choice=next((a for a in conflict['alternatives'] if a['id']==version_id),None);require(choice,'Choose a retained alternative.')
    require(conflict['table'] not in IMMUTABLE and conflict['table'] not in {'@events','@files'},'Immutable history needs recovery; it cannot be overwritten by choosing a version.')
    record_packet(r,[{'id':uid(),'table':conflict['table'],'key':conflict['key'],'value':choice['value'],'parents':heads(r,conflict['table'],conflict['key'])}]);materialize(r);return status(r)

def enable(r,workspace=None):
    require(not setting(r,'enabled',False),'This library already has a sync identity.')
    if workspace:
        require(re.fullmatch('[0-9a-f-]{36}',workspace),'Invalid library identity.')
        require(not r.one('SELECT id FROM projects LIMIT 1') and not r.one('SELECT id FROM runs LIMIT 1') and not r.one('SELECT id FROM transcripts LIMIT 1') and not r.one('SELECT id FROM people LIMIT 1') and not r.one('SELECT id FROM dimensions LIMIT 1'),'Connect another library into a new, empty local library.')
        # Only generated session/pricing seeds exist in a new connection target.
        with r.transaction():
            for t in ['session_types']:r.db.execute('DELETE FROM '+t)
            r.db.execute('UPDATE library SET id=?',(workspace,))
        meta=json.loads((r.root/'Library.json').read_text());meta['library_id']=workspace;atomic(r.root/'Library.json',canonical(meta))
        values=current(r)
        with r.transaction():
            for (t,key),v in values.items():r.db.execute('INSERT OR REPLACE INTO sync_baseline VALUES (?,?,?)',(t,key,canonical(v)))
    with r.transaction():put(r,'enabled',True)
    return capture(r)

def status(r):
    return {'enabled':setting(r,'enabled',False),'workspace':r.one('SELECT id FROM library')['id'],'device_id':r.device['id'],'device_name':r.device['name'],'pending_uploads':r.one("SELECT count(*) n FROM sync_packets WHERE state='outbox'")['n'],'waiting':r.one("SELECT count(*) n FROM sync_packets WHERE state='pending'")['n'],'conflicts':setting(r,'conflicts',[]),'error':setting(r,'apply_error'),'failures':r.rows("SELECT id,error FROM sync_packets WHERE error IS NOT NULL"),'folder':str(directory(r))}

def verify_journal(r):
    """Read-only check used by normal library backup/restore verification."""
    if not r.one("SELECT name FROM sqlite_master WHERE name='sync_packets'"):return
    for item in r.rows('SELECT * FROM sync_packets'):
        path=safe_path(r.root,'Workspace Sync/Packets/'+item['id']+'.json')
        require(path.is_file() and digest(path.read_bytes())==item['id'],'Missing or changed sync journal packet: '+item['id'])
        packet=strict_json(path.read_text());require(packet['workspace']==r.one('SELECT id FROM library')['id'],'Sync journal belongs to another library.')
        for value in packet['files']:bytes_for(r,value)
        if item['state']!='pending':
            for op in packet['operations']:
                v=r.one('SELECT * FROM sync_versions WHERE id=?',(op['id'],))
                require(v and v['packet_id']==item['id'] and v['table_name']==op['table'] and v['row_key']==op['key'] and strict_json(v['value_json'])==op['value'] and strict_json(v['parents_json'])==op['parents'],'Sync revision differs from its retained packet.')
