"""Transcript-only Verbatim handoff v1. Never resolves database IDs or merges people by name."""
import math,uuid
from common import require,strict_json,digest

FORMAT='verbatim-transcript-handoff'
def identifier(value):
    require(isinstance(value,str),'Missing handoff identity.')
    try:return str(uuid.UUID(value)).upper()
    except (ValueError,AttributeError):raise ValueError('Invalid handoff identity.')

def inspect(obj,raw,path):
    require(type(obj.get('schema_version')) is int and obj['schema_version']==1,'Unsupported Verbatim handoff schema version.')
    require(obj.get('completeness')=='complete','This handoff does not declare a complete transcript.')
    require(obj.get('variant') in ('original','deidentified'),'Unknown transcript version kind.')
    origin=identifier(obj.get('origin_recording_id'))
    variant=obj['variant'];version=obj.get('transcript_id')
    require(version=='original' if variant=='original' else obj.get('parent_transcript_id')=='original','Invalid transcript relationship.')
    if variant=='deidentified':version=identifier(version)
    def verified(key,hash_key):
        value=obj.get(key);require(isinstance(value,str),'Missing canonical handoff content.')
        require(digest(value.encode('utf-8'))==obj.get(hash_key),'The handoff content failed its integrity check.')
        decoded=strict_json(value);require(isinstance(decoded,dict),'Invalid handoff content object.');return decoded
    content=verified('canonical_content','content_sha256');metadata=verified('canonical_research','research_sha256')
    require(obj.get('revision_id')=='sha256:'+obj['content_sha256'],'Invalid handoff revision identity.')
    require(all(isinstance(k,str) and isinstance(v,str) for k,v in metadata.items()),'Research fields must be text values.')
    speakers=content.get('speakers');passages=content.get('passages')
    require(isinstance(speakers,list) and speakers and isinstance(passages,list) and passages,'The transcript has no speakers or passages.')
    result_speakers=[];known=set()
    for speaker in speakers:
        require(isinstance(speaker,dict) and isinstance(speaker.get('id'),str) and speaker['id'] and speaker['id'] not in known,'Invalid or duplicate speaker ID.')
        require(isinstance(speaker.get('label'),str) and speaker['label'].strip(),'A speaker label is missing.')
        require(speaker.get('role') in ['Participant','Interviewer','Other','Not assigned'],'Unknown speaker role.')
        known.add(speaker['id']);result_speakers.append({'id':speaker['id'],'label':speaker['label'],'role':{'Participant':'participant','Interviewer':'guide','Other':'other','Not assigned':'unassigned'}[speaker['role']]})
    groups=[];turns=set();segments=set()
    for row in passages:
        require(isinstance(row,dict) and isinstance(row.get('id'),str) and row['id'] and row['id'] not in turns,'Invalid or duplicate passage ID.')
        require(row.get('speaker_id') in known and isinstance(row.get('text'),str),'Invalid passage text or speaker.')
        ids=row.get('segment_ids');require(isinstance(ids,list) and all(isinstance(x,str) and x for x in ids) and len(ids)==len(set(ids)) and not segments.intersection(ids),'Invalid or duplicate source segment references.')
        require(isinstance(row.get('timestamp_label'),str) and type(row.get('recording_link')) is bool,'Invalid timestamp or recording reference.')
        start,end=row.get('start'),row.get('end')
        if row['recording_link']:
            require(all(type(x) in (int,float) and math.isfinite(x) for x in (start,end)) and 0<=start<=end,'Invalid recording interval.')
        else:require(start is None and end is None,'Untimed passages cannot declare recording positions.')
        turns.add(row['id']);segments.update(ids)
        groups.append({'source_turn_id':row['id'],'speaker':row['speaker_id'],'text':row['text'],'segments':ids,'timestamp':row['timestamp_label'],'start':start,'end':end,'recording_link':row['recording_link']})
    require(isinstance(obj.get('title'),str) and obj['title'].strip(),'Missing transcript title.')
    return {'format':'verbatim-handoff-v1','source_namespace':'verbatim' if variant=='original' else 'verbatim-deidentified','source_id':origin if variant=='original' else origin+'/'+version,'title':obj['title'],'speakers':result_speakers,'passages':groups,'metadata':metadata,'media_hash':obj.get('media_sha256') if variant=='original' else None,'warnings':[obj['warning']] if isinstance(obj.get('warning'),str) else [],'raw':raw,'path':str(path),'origin_recording_id':origin,'variant':variant,'transcript_version_id':version,'declared_content_sha256':obj['content_sha256']}

def namespaced(metadata,key):
    reference=metadata.get(key,'');namespace=metadata.get('reference_namespace','study')
    return namespace+':'+reference if reference else ''

def suggestions(repo,data):
    m=data['metadata']
    def match(table,key,code=None):
        reference=m.get(key);external=namespaced(m,key)
        if not reference:return None
        rows=repo.rows('SELECT id FROM '+table+' WHERE external_reference=?'+(' OR '+code+'=?' if code else ''),(external,reference) if code else (external,))
        return rows[0]['id'] if len(rows)==1 else None
    people={s['id']:match('people','speaker:'+s['id']) for s in data['speakers']}
    session_type=repo.rows('SELECT id FROM session_types WHERE lower(name)=lower(?) AND archived_at IS NULL',(m.get('session_type',''),))
    session=match('sessions','session_reference','session_code')
    if not session and data['variant']=='deidentified':
        parent=repo.one("SELECT session_id FROM transcripts WHERE source_namespace='verbatim' AND source_external_id=?",(data['origin_recording_id'],));session=parent['session_id'] if parent else None
    project=match('projects','project_reference','project_code')
    if not project and session:
        projects=repo.rows('SELECT project_id FROM project_sessions WHERE session_id=?',(session,))
        if len(projects)==1:project=projects[0]['project_id']
    for speaker_id,person in list(people.items()):
        if not person:continue
        memberships=repo.rows('SELECT project_id FROM project_people WHERE person_id=?',(person,))
        if (project and memberships and not any(r['project_id']==project for r in memberships)) or (not project and m.get('reference_namespace','study')=='study'):people[speaker_id]=None
    date=m.get('session_date','')
    if date:
        from datetime import date as Date
        try:require(Date.fromisoformat(date).isoformat()==date,'Invalid date.')
        except ValueError:date=''
    return {'project_id':project,'session_id':session,'session_type_id':session_type[0]['id'] if len(session_type)==1 else None,'occurred_on':date,'session_number':m.get('session_number',''),'external_reference':namespaced(m,'session_reference'),'people':{k:v for k,v in people.items() if v}}

def update_session(repo,session_id,request,stamp):
    if request.get('update_session_details'):
        from datetime import date
        occurred=request.get('occurred_on') or None
        if occurred:require(date.fromisoformat(occurred).isoformat()==occurred,'Use a valid session date.')
        repo.db.execute('UPDATE sessions SET occurred_on=?,session_type_id=?,session_number=?,external_reference=?,updated_at=? WHERE id=?',(occurred,request.get('session_type_id') or None,request.get('session_number') or None,request.get('external_reference') or None,stamp,session_id))
