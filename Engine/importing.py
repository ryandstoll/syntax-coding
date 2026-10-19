"""Versioned Verbatim/prepared-folder adapters and deterministic internal preparation."""
from pathlib import Path
import json, math, re
from common import now,uid,digest,canonical,require,strict_json
import handoff
from sentences import segment
ROOT=Path(__file__).resolve().parent
BLOCK_HEADERS=['Transcript ID','Block ID','Sequence','Speaker ID','Role','Timestamp','Full Text','Preceding Block ID','Source File']
SENT_HEADERS=['Transcript ID','Block ID','Sentence ID','Sentence Sequence','Sentence Text','Start Character','End Character']
BLOCK_KEYS=['transcript_id','block_id','sequence','speaker_id','role','timestamp','full_text','preceding_block_id','source_file']
SENT_KEYS=['transcript_id','block_id','sentence_id','sentence_sequence','sentence_text','start_character','end_character']
def role(value):return {'Participant':'participant','Interviewer':'guide','Other':'other','Not assigned':'unassigned','participant':'participant','guide':'guide','other':'other'}.get(value,'unassigned')
def input_text(previous,focal,sentences):
    preceding='NONE' if previous is None else f"Block ID: {previous['block_id']}\nSpeaker ID: {previous['speaker_id']}\nRole: {previous['role']}\nFull text:\n{previous['full_text']}"
    return (f"<input>\ntranscript_id: {focal['transcript_id']}\nfocal_block_id: {focal['block_id']}\n\n<preceding_block>\n{preceding}\n</preceding_block>\n<focal_block>\nBlock ID: {focal['block_id']}\nSpeaker ID: {focal['speaker_id']}\nRole: Participant\nFull text with supplied sentence IDs:\n"+''.join(f"[{s['sentence_id']}] "+s['sentence_text'] for s in sentences)+'\n</focal_block>\n</input>\n')
def safe_file(root,name):
    p=(root/name).resolve();require(p.is_relative_to(root.resolve()) and p.is_file(),'Missing or unsafe input file: '+name);return p

def prepared(path):
    import openpyxl
    path=Path(path)
    for name in ['Preparation Manifest.json','Prepared Transcript.xlsx','Coding Inputs.jsonl']:safe_file(path,name)
    require((path/'Individual Inputs').is_dir(),'Individual Inputs/ is missing.')
    m=json.loads((path/'Preparation Manifest.json').read_bytes());v=m.get('validation',{})
    required_checks={'all_source_characters_accounted_for','responses_exactly_match_source_slices','sentence_text_exactly_equals_original_slice','sentence_concatenation_exactly_reconstructs_response','exactly_one_input_per_participant_in_source_order','input_bundle_exact_expected_content'}
    require(v.get('status')=='PASS' and required_checks.issubset(v.get('checks',{})) and all(x=='PASS' for x in v['checks'].values()),'The preparation manifest does not show complete passing integrity checks.')
    require(not m.get('unresolved_problems'),'The preparation reports unresolved problems.')
    allowed={'Prepared Transcript.xlsx','Coding Inputs.jsonl'}
    require(allowed.issubset(m.get('output_sha256',{})),'Required prepared file hashes are missing.')
    for name,h in m.get('output_sha256',{}).items():
        if name in allowed or name.startswith('Individual Inputs/'):
            require(digest(safe_file(path,name).read_bytes())==h,'Prepared file hash mismatch: '+name)
    book=openpyxl.load_workbook(path/'Prepared Transcript.xlsx',data_only=False)
    require(book.sheetnames==['Response Blocks','Sentences'],'Prepared workbook must have Response Blocks and Sentences sheets.')
    def read_sheet(name,headers,keys):
        ws=book[name];require([c.value for c in ws[1]]==headers,'Unexpected prepared workbook columns: '+name)
        result=[]
        for row in ws.iter_rows(min_row=2):
            require(all(c.data_type!='f' for c in row),'Prepared workbook contains a formula.')
            result.append(dict(zip(keys,[c.value if c.value is not None else '' for c in row])))
        return result
    blocks=read_sheet('Response Blocks',BLOCK_HEADERS,BLOCK_KEYS);sentences=read_sheet('Sentences',SENT_HEADERS,SENT_KEYS);book.close()
    require(blocks,'Prepared workbook contains no blocks.')
    tid=m.get('transcript_id');require(tid and all(b['transcript_id']==tid for b in blocks),'Transcript identities differ across preparation records.')
    require(len({b['block_id'] for b in blocks})==len(blocks),'Duplicate block identity.')
    require([b['sequence'] for b in blocks]==list(range(1,len(blocks)+1)),'Blocks are not in canonical sequence.')
    inputs=[json.loads(line) for line in (path/'Coding Inputs.jsonl').read_bytes().decode('utf-8').splitlines() if line.strip()]
    files=sorted((path/'Individual Inputs').glob('*.txt'),key=lambda f:int(f.name.split('_',1)[0]) if f.name.split('_',1)[0].isdigit() else -1)
    focal=[b for b in blocks if role(b['role'])=='participant']
    require(len(files)==len(inputs)==len(focal),'Each participant block must have exactly one coding input.')
    require([(r['transcript_id'],r['focal_block_id']) for r in inputs]==[(tid,b['block_id']) for b in focal],'JSONL order differs from transcript order, or identities repeat.')
    for i,(record,file,b) in enumerate(zip(inputs,files,focal),1):
        require(re.match(r'^'+str(i).zfill(3)+r'_',file.name) is not None,'Individual filename prefix differs from JSONL order.')
        require(file.read_bytes().decode('utf-8')==record['input_text'],'Individual input differs from canonical input text.')
        prev=blocks[b['sequence']-2] if b['sequence']>1 else None
        ss=[s for s in sentences if s['block_id']==b['block_id']]
        require(record.get('focal_block')==b and record.get('preceding_block')==prev and record.get('focal_sentences')==ss,'Prepared focal/context/sentence mapping disagrees.')
        require(record['input_text']==input_text(prev,b,ss),'Input does not contain the exact full focal block and only its immediate preceding block.')
        require(len({s['sentence_id'] for s in ss})==len(ss),'Duplicate sentence ID within a focal block.')
        cursor=0
        for n,s in enumerate(ss,1):
            require(s['transcript_id']==tid and s['sentence_sequence']==n and s['start_character']==cursor and s['end_character']>cursor,'Invalid sentence identity/sequence/partition.')
            require(s['sentence_text']==b['full_text'][cursor:s['end_character']],'Sentence text does not match source span.');cursor=s['end_character']
        require(cursor==len(b['full_text']) and ss,'Sentences do not partition the complete focal text.')
    require(len(sentences)==sum(len(r['focal_sentences']) for r in inputs),'Unexpected sentence records outside participant blocks.')
    require(all(b.get('preceding_block_id','')==(blocks[i-1]['block_id'] if i else '') for i,b in enumerate(blocks)),'Incorrect preceding-block references.')
    counts=m.get('counts',{})
    require(all(counts.get(k)==n for k,n in [('total_blocks',len(blocks)),('participant_blocks',len(focal)),('sentences',len(sentences)),('coding_inputs',len(inputs))]),'Manifest counts disagree with the prepared data.')
    sm=m.get('speaker_mapping',{});speakers=[]
    for key in dict.fromkeys(b['speaker_id'] for b in blocks):
        mapping=next((v for v in sm.values() if v.get('speaker_id')==key),{})
        b=next(b for b in blocks if b['speaker_id']==key)
        speakers.append({'id':key,'label':mapping.get('source_label') or key,'role':role(b['role'])})
    return {'format':'prepared-folder-v1','source_id':tid,'title':Path(m.get('source_filename',path.name)).stem,'speakers':speakers,'metadata':m.get('source_metadata',{}),'warnings':['Original source availability is recorded from the preparation manifest; prepared text is not reconstructed into an original source.'],'blocks':blocks,'sentences':sentences,'inputs':inputs,'manifest':m,'raw':(path/'Preparation Manifest.json').read_bytes(),'passages':[], 'path':str(path)}

def inspect(path):
    p=Path(path).expanduser().resolve()
    if p.is_dir() and (p/'Preparation Manifest.json').is_file():return prepared(p)
    source=p/'Project.json' if p.is_dir() else p
    require(source.is_file(),'Select a transcript file or a Verbatim portable project.')
    data=source.read_bytes();warnings=[]
    if source.suffix.lower()=='.json':
        obj=strict_json(data.decode("utf-8"));require(isinstance(obj,dict),"The transcript JSON must be an object.")
        if obj.get("format")==handoff.FORMAT:return handoff.inspect(obj,data,p)
        if 'segments' in obj and 'speakers' in obj:
            require(obj.get('schemaVersion',1)==1,'Unsupported Verbatim portable schema version.')
            require(not obj.get('fullTextDraft'),'Apply or discard the unapplied full-text draft in Verbatim before importing.')
            speakers=[{'id':str(s['id']),'label':s['name'],'role':role(s.get('role'))} for s in obj['speakers']]
            require(len({s['id'] for s in speakers})==len(speakers),'Duplicate speaker ID.')
            known={s['id'] for s in speakers};segments=obj['segments'];require(segments,'The transcript has no passages.')
            require(len({s['id'] for s in segments})==len(segments),'Duplicate segment ID.')
            groups=[]
            for seg in segments:
                require(seg.get('speakerID') in known,'A passage has no valid assigned speaker.')
                require(all(isinstance(seg.get(k,0),(int,float)) and math.isfinite(seg.get(k,0)) for k in ['start','end']),'Invalid recording position.')
                require(seg.get('start',0)>=0 and seg.get('end',0)>=seg.get('start',0),'Invalid recording interval.')
                key=str(seg.get('turnID',seg['id']))
                if groups and groups[-1]['source_turn_id']==key:
                    g=groups[-1];require(g['speaker']==seg['speakerID'],'A source turn changes speakers.')
                    g['text']+=seg.get('leadingSeparator',' ')+seg['text'];g['segments'].append(seg['id']);g['end']=seg.get('end')
                else:groups.append({'source_turn_id':key,'speaker':seg['speakerID'],'text':seg['text'],'segments':[seg['id']],'start':seg.get('start'),'end':seg.get('end'),'recording_link':not seg.get('untimed',False)})
            require(len({g['source_turn_id'] for g in groups})==len(groups),'A source turn ID is reused nonconsecutively.')
            order=obj.get('turnOrder')
            if order is not None:
                require(len(order)==len(set(order)) and set(order)=={g['source_turn_id'] for g in groups},'The edited transcript order is incomplete or invalid.')
                by={g['source_turn_id']:g for g in groups};groups=[by[x] for x in order]
            labels=obj.get('timestampLabels') or {}
            for g in groups:g['timestamp']=labels.get(g['source_turn_id'],'')
            return {'format':'verbatim-portable-v1','source_id':str(obj.get('originRecordingID') or obj['id']),'title':obj.get('title') or p.stem,'speakers':speakers,'passages':groups,'metadata':obj.get('metadata',{}),'media_hash':obj.get('sourceHash'),'warnings':warnings,'raw':data,'path':str(p)}
        require(obj.get('schema_version')==1 and isinstance(obj.get('passages'),list),'Unsupported transcript JSON format.')
        speakers=[];groups=[]
        for row in obj['passages']:
            require(row.get('speaker'),'This JSON omitted speakers. Export with speaker labels from Verbatim.')
            label=row['speaker']
            if label not in [s['id'] for s in speakers]:speakers.append({'id':label,'label':label,'role':'unassigned'})
            groups.append({'source_turn_id':row.get('turn_id'),'speaker':label,'text':row['text'],'segments':row.get('segment_ids',[]),'timestamp':row.get('timestamp_label',''),'start':row.get('start'),'end':row.get('end'),'recording_link':row.get('recording_link',row.get('start') is not None)})
        warnings.append('This export does not establish transcript completeness or supply persistent recording identity. Confirm the intended content and speaker roles.')
        return {'format':'verbatim-json-v1','source_id':None,'title':obj.get('title') or p.stem,'speakers':speakers,'passages':groups,'metadata':{'declared_language':obj.get('language')},'media_hash':obj.get('source_hash'),'warnings':warnings,'raw':data,'path':str(p)}
    require(source.suffix.lower() in ['.txt','.md'],'Use a Verbatim portable project, transcript JSON, research text, or prepared folder.')
    text=data.decode('utf-8');metadata={};offset=0
    header=re.match(r'\A(?:\ufeff)?---\r?\n(.*?)\r?\n---\r?\n\r?\n',text,re.S)
    if header:
        for line in header.group(1).splitlines():
            require(':' in line,'Invalid metadata header.');k,v=line.split(':',1);require(k not in metadata,'Duplicate metadata field.');metadata[k]=v.lstrip(' ')
        offset=header.end()
    pattern=re.compile(r"^([A-Z][A-Z0-9 ._'’\-]*?)(?: \(([0-9:]+)\))?\r?\n",re.M)
    matches=list(pattern.finditer(text,offset));require(matches,'No unambiguous speaker-labeled turns found. Use Verbatim’s research export.')
    require(not text[offset:matches[0].start()].strip(),'Text precedes the first speaker label.')
    groups=[];speakers=[]
    for n,m in enumerate(matches):
        end=matches[n+1].start() if n+1<len(matches) else len(text);body=text[m.end():end]
        # The research-format delimiter is exactly two line terminators; preserve all response whitespace before it.
        if n+1<len(matches):
            require(body.endswith('\n\n') or body.endswith('\r\n\r\n'),'Ambiguous speaker label inside a response. Use a structured export.')
            body=body[:-4] if body.endswith('\r\n\r\n') else body[:-2]
        elif body.endswith('\n'):body=body[:-2] if body.endswith('\r\n') else body[:-1]
        label=m.group(1)
        if label not in [s['id'] for s in speakers]:speakers.append({'id':label,'label':label,'role':'guide' if label=='INTERVIEWER' else 'unassigned'})
        groups.append({'source_turn_id':None,'speaker':label,'text':body,'segments':[],'timestamp':m.group(2) or '', 'recording_link':False})
    return {'format':'research-text-v1','source_id':metadata.get('transcript_id'),'title':source.stem,'speakers':speakers,'passages':groups,'metadata':metadata,'warnings':['Confirm parsed turns and speaker roles before preparing.'],'raw':data,'path':str(p)}

def source_namespace(data):
    if data['format']=='verbatim-handoff-v1':return data['source_namespace']
    if data['format']=='verbatim-portable-v1':return 'verbatim'
    if data['format']=='prepared-folder-v1':return 'prepared:'+str(data['manifest'].get('source_sha256') or digest(data['raw']))
    return data['format']

def known_source(repo,namespace,source_id):
    if not source_id:return None
    rows=repo.rows("SELECT t.* FROM transcripts t WHERE (t.source_namespace=? AND t.source_external_id=?) OR t.id IN (SELECT transcript_id FROM transcript_source_links WHERE namespace=? AND external_id=?)",(namespace,source_id,namespace,source_id))
    require(len(rows)<2,"This source identity links to conflicting transcripts. Resolve it before importing.")
    return rows[0] if rows else None

def preview(repo,path):
    data=inspect(path)
    existing=known_source(repo,source_namespace(data),data['source_id'])
    if data['format']=='verbatim-handoff-v1':data['research_suggestions']=handoff.suggestions(repo,data)
    return {k:v for k,v in data.items() if k not in ['raw','blocks','sentences','inputs','manifest']}|{'passage_count':len(data.get('blocks',data['passages'])),'sample':[{'speaker':b.get('speaker',b.get('speaker_id')),'text':b.get('text',b.get('full_text'))} for b in data.get('blocks',data['passages'])[:4]],'existing_transcript':existing,'existing_speakers':repo.rows('SELECT source_speaker_id,person_id,role FROM speakers WHERE transcript_revision_id=?',(existing['current_revision_id'],)) if existing else []}

def import_transcript(repo,request):
    data=inspect(request['path']);project=request['project_id'];stamp=now();mapping=request.get('speakers',{})
    if data['format']=='verbatim-handoff-v1' and request.get('occurred_on'):
        from datetime import date
        require(date.fromisoformat(request['occurred_on']).isoformat()==request['occurred_on'],'Use a valid session date.')
    require(repo.one('SELECT id FROM projects WHERE id=?',(project,)),'Select a research project.')
    require(request.get('confirmed_content'), 'Confirm this is the intended transcript before importing.')
    for speaker in data['speakers']:
        override=mapping.get(speaker['id'],{});speaker.update(override)
        require(speaker['role'] in ['participant','guide','other'],'Assign a role to every speaker.')
        if speaker['role']=='participant':require(speaker.get('person_id') and repo.one('SELECT id FROM people WHERE id=?',(speaker['person_id'],)),'Link each participant speaker to a person.')
        if speaker.get('person_id'):require(repo.one('SELECT id FROM people WHERE id=?',(speaker['person_id'],)),'Unknown person mapping.')
    require(any(s['role']=='participant' for s in data['speakers']),'Identify at least one participant speaker.')
    namespace=source_namespace(data)
    existing=known_source(repo,namespace,data['source_id'])
    if request.get('existing_transcript_id'):
        linked=repo.one('SELECT * FROM transcripts WHERE id=?',(request['existing_transcript_id'],));require(linked,'The linked transcript no longer exists.')
        require(not existing or existing['id']==linked['id'],'This source already belongs to a different transcript.')
        if data['format']=='verbatim-handoff-v1':
            known_kind={'verbatim':'original','verbatim-deidentified':'deidentified'}.get(linked['source_namespace'])
            require(known_kind is None or known_kind==data['variant'],'Original and de-identified versions must remain separate transcripts.')
        existing=linked
    content={'adapter':data['format'],'speakers':data['speakers'],'passages':data.get('blocks',data['passages'])}
    source_hash=digest(canonical({'source_sha256':data['manifest'].get('source_sha256'),'speakers':data['speakers']})) if data['format']=='prepared-folder-v1' and data['manifest'].get('source_sha256') else digest(canonical(content))
    imported_hash=digest(canonical({'source':source_hash,'blocks':data.get('blocks'),'sentences':data.get('sentences'),'inputs':[r['input_text'] for r in data.get('inputs',[])]})) if data['format']=='prepared-folder-v1' else None
    existing_rev=repo.one('SELECT * FROM transcript_revisions WHERE transcript_id=? AND source_content_sha256=?',(existing['id'],source_hash)) if existing else None
    if not data['source_id'] and not existing:
        candidate=repo.one('SELECT tr.*,t.session_id FROM transcript_revisions tr JOIN transcripts t ON t.id=tr.transcript_id JOIN import_receipts ir ON ir.transcript_revision_id=tr.id WHERE ir.source_asset_id=?',(digest(data['raw']),))
        require(not candidate,'This file was already imported. Link it to its existing transcript explicitly instead of creating a duplicate.')
    if existing_rev:
        prep=repo.one('SELECT id FROM preparations WHERE transcript_revision_id=? AND (? IS NULL OR content_sha256=?) ORDER BY revision_number DESC',(existing_rev['id'],imported_hash,imported_hash))
        if prep:
            if data['format']=='verbatim-handoff-v1':
                with repo.transaction():
                    repo.insert('import_receipts',id=uid(),transcript_revision_id=existing_rev['id'],source_asset_id=repo.asset(data['raw']),source_path=data['path'],created_at=stamp)
                    handoff.update_session(repo,existing['session_id'],request,stamp)
                    repo.db.execute('INSERT OR IGNORE INTO transcript_source_links VALUES (?,?,?)',(namespace,data['source_id'],existing['id']))
            return {'transcript_id':existing['id'],'preparation_id':prep['id'],'reused':True} 
    config=json.loads((ROOT/'segmentation.json').read_text());engine_hash=digest((ROOT/'sentences.py').read_bytes()+(ROOT/'segmentation.json').read_bytes())
    source_tid=data.get('manifest',{}).get('transcript_id') or ('T_'+uid().replace('-',''))
    source_speakers={s['id']:s for s in data['speakers']};raw_blocks=data.get('blocks');raw_sentences=data.get('sentences')
    if raw_blocks is None:
        raw_blocks=[]
        for passage in data['passages']:
            sid=passage['speaker'];sp=source_speakers[sid]
            if raw_blocks and raw_blocks[-1]['speaker_id']==sid:raw_blocks[-1]['full_text']+='\n'+passage['text']
            else:raw_blocks.append({'transcript_id':source_tid,'block_id':f'B{len(raw_blocks)+1:03d}','sequence':len(raw_blocks)+1,'speaker_id':sid,'role':'Participant' if sp['role']=='participant' else 'Interviewer' if sp['role']=='guide' else 'Other','timestamp':passage.get('timestamp',''),'full_text':passage['text'],'preceding_block_id':f'B{len(raw_blocks):03d}' if raw_blocks else '', 'source_file':Path(request['path']).name})
        require(all(b['full_text'] for b in raw_blocks if b['role']=='Participant'),'An empty participant block cannot be prepared; correct or explicitly remove it in the source.')
        _,raw_sentences=segment(raw_blocks,config)
    else:
        # Imported preparation role/IDs/text are frozen, including sentence and request mapping.
        require(all(role(b['role'])==source_speakers[b['speaker_id']]['role'] for b in raw_blocks),'Speaker role changes require preparing a new source revision, not reinterpreting a locked preparation.')
    require(raw_blocks and raw_sentences,'No eligible participant responses were prepared.')
    with repo.transaction():
        session_id=existing['session_id'] if existing else request.get('session_id') or uid()
        if not repo.one('SELECT id FROM sessions WHERE id=?',(session_id,)):
            repo.insert('sessions',id=session_id,session_code='S-'+session_id[:8],title=request.get('session_title') or data['title'],session_type_id=request.get('session_type_id') or None,occurred_on=request.get('occurred_on') or None,session_number=request.get('session_number') or None,external_reference=request.get('external_reference') or None,created_at=stamp,updated_at=stamp)
        if data['format']=='verbatim-handoff-v1':handoff.update_session(repo,session_id,request,stamp)
        repo.db.execute('INSERT OR IGNORE INTO project_sessions VALUES (?,?)',(project,session_id))
        for speaker in data['speakers']:
            person=speaker.get('person_id')
            if person:
                repo.db.execute('INSERT OR IGNORE INTO session_people VALUES (?,?,?,NULL)',(session_id,person,speaker['role']))
                repo.db.execute('INSERT OR IGNORE INTO project_people(project_id,person_id,project_person_code,role) VALUES (?,?,?,?)',(project,person,person[:8],speaker['role']))
        transcript_id=existing['id'] if existing else uid()
        if not existing:repo.insert('transcripts',id=transcript_id,session_id=session_id,transcript_code='T-'+transcript_id[:8],title=data['title'],source_application='Verbatim' if data['format'].startswith('verbatim') else 'Imported',source_namespace=namespace if data['source_id'] else None,source_external_id=data['source_id'],created_at=stamp)
        if data['format']=='verbatim-handoff-v1':repo.db.execute('INSERT OR IGNORE INTO transcript_source_links VALUES (?,?,?)',(namespace,data['source_id'],transcript_id))
        source_asset=repo.asset(data['raw']);speaker_ids={}
        if existing_rev:
            rev_id=existing_rev['id'];speaker_ids={sp['source_speaker_id']:sp['id'] for sp in repo.rows('SELECT * FROM speakers WHERE transcript_revision_id=?',(rev_id,))}
        else:
            rev_id=uid();number=repo.one('SELECT count(*) n FROM transcript_revisions WHERE transcript_id=?',(transcript_id,))['n']+1
            repo.insert('transcript_revisions',id=rev_id,transcript_id=transcript_id,revision_number=number,source_asset_id=source_asset,source_content_sha256=source_hash,source_format=data['format'],import_adapter=data['format'],adapter_version='1.0',source_metadata_json=canonical(data['metadata']),media_sha256=data.get('media_hash'),created_at=stamp)
            for sp in data['speakers']:
                sid=uid();speaker_ids[sp['id']]=sid
                repo.insert('speakers',id=sid,transcript_revision_id=rev_id,source_speaker_id=sp['id'],label=sp['label'],role=sp['role'],person_id=sp.get('person_id'))
        for i,p in enumerate(data['passages'],1):repo.insert('passages',id=uid(),transcript_revision_id=rev_id,sequence=i,speaker_id=speaker_ids[p['speaker']],source_turn_id=p.get('source_turn_id'),source_segment_ids_json=canonical(p.get('segments',[])),full_text=p['text'],timestamp_label=p.get('timestamp'),start_seconds=p.get('start'),end_seconds=p.get('end'),recording_link=int(p.get('recording_link',False)))
        prep_id=uid();prep_hash=imported_hash or digest(canonical({'revision':source_hash,'engine':engine_hash,'blocks':raw_blocks,'sentences':raw_sentences}))
        manifest=dict(data.get('manifest') or {})
        if data['format']=='prepared-folder-v1':
            original=Path(request['path']);archive={}
            for name in ['Prepared Transcript.xlsx','Coding Inputs.jsonl','Preparation Manifest.json']+['Individual Inputs/'+p.name for p in sorted((original/'Individual Inputs').glob('*.txt'))]:archive[name]=repo.asset(safe_file(original,name).read_bytes())
            manifest={'original_manifest':manifest,'syntax_import_assets':archive}
        manifest=manifest or {'application':'Syntax','version':'1.0','source_sha256':digest(data['raw']),'engine_sha256':engine_hash,'sentence_configuration':config,'integrity_status':'valid'}
        repo.insert('preparations',id=prep_id,transcript_revision_id=rev_id,revision_number=repo.one('SELECT count(*) n FROM preparations WHERE transcript_revision_id=?',(rev_id,))['n']+1,source_transcript_id=source_tid,engine_id='imported-preparation' if data['format']=='prepared-folder-v1' else 'syntax-lossless',engine_version=data.get('manifest',{}).get('preprocessing_script',{}).get('version','unavailable') if data['format']=='prepared-folder-v1' else '1.0.0',engine_sha256=data.get('manifest',{}).get('preprocessing_script',{}).get('sha256','unavailable') if data['format']=='prepared-folder-v1' else engine_hash,configuration_json=canonical(data.get('manifest',{}).get('sentence_segmentation_configuration',{}) if data['format']=='prepared-folder-v1' else config),content_sha256=prep_hash,original_offset_convention='zero-based Unicode code points; exclusive ends',manifest_asset_id=repo.asset(canonical(manifest)),imported_prepared=int(data['format']=='prepared-folder-v1'),integrity_status='valid',created_at=stamp)
        block_ids={}
        for b in raw_blocks:
            bid=uid();block_ids[b['block_id']]=bid
            repo.insert('blocks',id=bid,preparation_id=prep_id,block_label=b['block_id'],sequence=b['sequence'],speaker_id=speaker_ids[b['speaker_id']],full_text=b['full_text'],timestamp_label=b.get('timestamp'))
        passages=repo.rows('SELECT * FROM passages WHERE transcript_revision_id=? ORDER BY sequence',(rev_id,));pi=0
        for b in raw_blocks:
            cursor=0;ordinal=1
            while pi<len(passages) and passages[pi]['speaker_id']==speaker_ids[b['speaker_id']]:
                p=passages[pi];sep='' if ordinal==1 else '\n';cursor+=len(sep)
                require(b['full_text'][cursor:cursor+len(p['full_text'])]==p['full_text'],'Source/block mapping failed exact preservation.')
                repo.insert('block_sources',block_id=block_ids[b['block_id']],ordinal=ordinal,passage_id=p['id'],passage_start=0,passage_end=len(p['full_text']),block_start=cursor,block_end=cursor+len(p['full_text']),inserted_separator=sep)
                cursor+=len(p['full_text']);ordinal+=1;pi+=1
        for s in raw_sentences:repo.insert('sentences',id=uid(),block_id=block_ids[s['block_id']],sentence_label=s['sentence_id'],sequence=s['sentence_sequence'],full_text=s['sentence_text'],start_character=s['start_character'],end_character=s['end_character'])
        for i,b in enumerate([b for b in raw_blocks if role(b['role'])=='participant'],1):
            ss=[s for s in raw_sentences if s['block_id']==b['block_id']];prev=raw_blocks[b['sequence']-2] if b['sequence']>1 else None
            exact=data['inputs'][i-1]['input_text'] if 'inputs' in data else input_text(prev,b,ss)
            repo.insert('prepared_inputs',preparation_id=prep_id,block_id=block_ids[b['block_id']],input_order=i,input_asset_id=repo.asset(exact))
        repo.db.execute('UPDATE transcripts SET current_revision_id=? WHERE id=?',(rev_id,transcript_id))
        repo.insert('import_receipts',id=uid(),transcript_revision_id=rev_id,source_asset_id=source_asset,source_path=data['path'],created_at=stamp)
    return {'transcript_id':transcript_id,'preparation_id':prep_id,'blocks':len(raw_blocks),'focal_responses':sum(b['role']=='Participant' for b in raw_blocks),'reused':False}
