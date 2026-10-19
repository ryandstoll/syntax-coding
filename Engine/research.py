"""Research identities, dated relationships and project-defined typed attributes."""
import json, re, math
from datetime import date
from common import now,uid,require,canonical
FIELDS={
'projects':['project_code','name','description','external_reference'],
'people':['display_name','role','external_reference','notes'],
'organizations':['organization_code','name','external_reference','notes','organization_type','industry','location'],
'sessions':['session_number','session_code','title','session_type_id','occurred_on','started_at','time_zone','duration_seconds','external_reference','notes'],
'affiliations':['person_id','organization_id','role','job_title','department','starts_on','ends_on','notes']}
TARGETS={'people','organizations','project_people','affiliations','project_organizations'}

def dates(data,start='starts_on',end='ends_on'):
    for key in ['occurred_on','starts_on','ends_on','enrolled_on','withdrawn_on']:
        if data.get(key):
            try:
                require(isinstance(data[key],str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}',data[key])),'Use YYYY-MM-DD.')
                date.fromisoformat(data[key])
            except (ValueError,TypeError):raise ValueError(key.replace('_',' ').capitalize()+' must be YYYY-MM-DD.')
        if key in data and not data[key]:data[key]=None
    require(not data.get(start) or not data.get(end) or data[end]>=data[start],'End date cannot precede start date.')

def save_record(repo,kind,fields,new_id=None):
    require(kind in FIELDS,'Unknown research record type.')
    data={k:v for k,v in fields.items() if k in FIELDS[kind]};identifier=fields.get('id') or new_id or uid()
    for key in {'projects':['name'],'people':['display_name'],'organizations':['name'],'sessions':['title'],'affiliations':['person_id','organization_id','role']}[kind]:require(str(data.get(key,'')).strip(),key.replace('_',' ').capitalize()+' is required.')
    if kind=='people':
        if not fields.get('id'):data.setdefault('role','participant')
        if 'role' in data:require(data['role'] in ('participant','guide'),'Choose Participant or Guide.')
    dates(data);stamp=now()
    with repo.transaction():
        if fields.get('id'):
            require(repo.one(f'SELECT id FROM {kind} WHERE id=?',(identifier,)),'Record does not exist.')
            if kind!='affiliations':data['updated_at']=stamp
            repo.db.execute(f'UPDATE {kind} SET '+','.join(k+'=?' for k in data)+' WHERE id=?',(*data.values(),identifier))
        else:
            if kind in ['projects','organizations','sessions']:
                key={'projects':'project_code','organizations':'organization_code','sessions':'session_code'}[kind]
                data[key]=data.get(key) or kind[:1].upper()+'-'+identifier[:8]
            if kind!='affiliations':data.update(created_at=stamp,updated_at=stamp)
            repo.insert(kind,id=identifier,**data)
        if kind=='sessions':
            for project in fields.get('project_ids',[]):repo.db.execute('INSERT OR IGNORE INTO project_sessions VALUES (?,?)',(project,identifier))
            for p in fields.get('members',[]):repo.db.execute('INSERT OR REPLACE INTO session_people VALUES (?,?,?,?)',(identifier,p['person_id'],p['role'],p.get('participant_session_number')))
        if kind=='projects':
            for link in fields.get('people',[]):save_membership(repo,'project_people',dict(link,project_id=identifier,code=link.get('code')))
            for link in fields.get('organizations',[]):save_membership(repo,'project_organizations',dict(link,project_id=identifier))
    return {'id':identifier}

def save_membership(repo,kind,p):
    require(kind in ('project_people','project_organizations'),'Unknown membership type.')
    person=kind=='project_people';key='person_id' if person else 'organization_id';table='people' if person else 'organizations'
    require(repo.one('SELECT id FROM projects WHERE id=?',(p.get('project_id'),)) and repo.one(f'SELECT id FROM {table} WHERE id=?',(p.get(key),)),'Choose a project and '+('person.' if person else 'organization.'))
    old=repo.one(f'SELECT * FROM {kind} WHERE id=?',(p.get('id'),)) if p.get('id') else None
    if person:
        current=repo.one('SELECT role FROM people WHERE id=?',(p[key],))['role']
        membership_role=old['role'] if old else current
        require(membership_role,'Choose Participant or Guide on the person before adding project membership.')
    else:membership_role=p.get('role')
    require(str(membership_role or '').strip(),'Specify the relationship role.')
    data={'project_id':p['project_id'],key:p[key],'role':membership_role}
    if person:
        data.update(project_person_code=p.get('project_person_code') or p.get('code') or p[key][:8],cohort=p.get('cohort') or None,enrolled_on=p.get('enrolled_on') or p.get('starts_on') or None,withdrawn_on=p.get('withdrawn_on') or p.get('ends_on') or None,notes=p.get('notes') or None)
        dates(data,'enrolled_on','withdrawn_on')
    else:
        data.update(starts_on=p.get('starts_on') or None,ends_on=p.get('ends_on') or None);dates(data)
    identifier=p.get('id')
    with repo.transaction():
        old=repo.one(f'SELECT * FROM {kind} WHERE id=?',(identifier,)) if identifier else None
        if old:
            require(old[key]==p[key] and old['project_id']==p['project_id'],'A relationship cannot be moved to another identity or project.')
            repo.db.execute(f'UPDATE {kind} SET '+','.join(k+'=?' for k in data)+' WHERE id=?',(*data.values(),identifier))
        else:
            # Legacy import callers retrieve the existing membership, preserving its identity and attributes.
            existing=repo.one(f'SELECT * FROM {kind} WHERE project_id=? AND {key}=? AND role=?'+('' if person else ' AND COALESCE(starts_on,\'\')=COALESCE(?,\'\')'),(p['project_id'],p[key],membership_role)+(() if person else (data.get('starts_on'),)))
            if existing:
                require(not identifier or identifier==existing['id'],'This project relationship already exists. Edit the existing relationship instead.')
                identifier=existing['id'];repo.db.execute(f'UPDATE {kind} SET '+','.join(k+'=?' for k in data)+' WHERE id=?',(*data.values(),identifier))
            else:
                identifier=identifier or uid();repo.insert(kind,id=identifier,**data)
    return {'id':identifier}

def save_profile(repo,p):
    kind=p['kind'];require(kind in ('people','organizations'),'Choose a person or organization.')
    fields=dict(p['fields']);identifier=fields.get('id') or p.get('new_id') or uid()
    with repo.transaction():
        for draft in p.get('related_records',[]):
            other='organizations' if kind=='people' else 'people'
            require(draft['kind']==other,'Only the linked person or organization may be created here.')
            require(not repo.one(f'SELECT id FROM {other} WHERE id=?',(draft['id'],)),'A linked draft already exists. Reopen the editor.')
            save_record(repo,other,draft['fields'],new_id=draft['id'])
        save_record(repo,kind,fields,new_id=identifier)
        for link in p.get('affiliations',[]):
            data=dict(link);owner='person_id' if kind=='people' else 'organization_id';data[owner]=identifier
            old=repo.one('SELECT * FROM affiliations WHERE id=?',(data.get('id'),))
            if old:require(old[owner]==identifier and all(old[k]==data.get(k) for k in ('person_id','organization_id')),'Create a new affiliation to link different identities.')
            else:data.pop('id',None)
            saved=save_record(repo,'affiliations',data,new_id=link.get('id'))
            require(saved['id']==link.get('id'),'Affiliation identity changed.')
        for link in p.get('memberships',[]):
            data=dict(link);data['person_id' if kind=='people' else 'organization_id']=identifier
            save_membership(repo,'project_people' if kind=='people' else 'project_organizations',data)
        for value in p.get('research_values',[]):
            definition=repo.one('SELECT * FROM research_fields WHERE id=?',(value['field_id'],));require(definition,'Research field does not exist.')
            record_id=value.get('record_id') or identifier
            target=definition['target_kind']
            allowed=target==kind and record_id==identifier
            if target in ('project_people','project_organizations','affiliations'):
                row=repo.one(f'SELECT * FROM {target} WHERE id=?',(record_id,))
                allowed=bool(row and row.get('person_id' if kind=='people' else 'organization_id')==identifier)
            require(allowed,'Research value belongs to another record.')
            save_value(repo,definition,record_id,value.get('value'))
    return {'id':identifier}

def target_record(repo,definition,record_id):
    kind=definition['target_kind'];row=repo.one(f'SELECT * FROM {kind} WHERE id=?',(record_id,));require(row,'Research field record does not exist.')
    project=definition['project_id']
    if kind=='people':require(repo.one('SELECT id FROM project_people WHERE project_id=? AND person_id=?',(project,record_id)),'Person must belong to this project.')
    elif kind=='organizations':require(repo.one('SELECT id FROM project_organizations WHERE project_id=? AND organization_id=?',(project,record_id)),'Organization must belong to this project.')
    elif kind=='affiliations':require(repo.one('SELECT id FROM project_people WHERE project_id=? AND person_id=?',(project,row['person_id'])),'Affiliated person must belong to this project.')
    else:require(row['project_id']==project,'Relationship belongs to a different project.')
    return row

def save_value(repo,definition,record_id,value):
    target_record(repo,definition,record_id)
    if value is None or value=='' or value==[]:
        repo.db.execute('DELETE FROM research_values WHERE field_id=? AND record_id=?',(definition['id'],record_id));return
    typ=definition['data_type'];options=json.loads(definition['options_json'])
    if typ=='text':require(isinstance(value,str),'Enter text for '+definition['label']+'.')
    elif typ=='number':require(type(value) in (int,float) and math.isfinite(value),'Enter a finite number for '+definition['label']+'.')
    elif typ=='date':
        require(isinstance(value,str),'Enter a date for '+definition['label']+'.')
        try:
            require(bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}',value)),'Use YYYY-MM-DD.')
            date.fromisoformat(value)
        except ValueError:raise ValueError('Enter YYYY-MM-DD for '+definition['label']+'.')
    elif typ=='choice':require(value in options,'Choose an available option for '+definition['label']+'.')
    else:require(isinstance(value,list) and all(isinstance(x,str) and x in options for x in value) and len(value)==len(set(value)),'Choose distinct available options for '+definition['label']+'.')
    repo.db.execute('INSERT INTO research_values VALUES (?,?,?,?) ON CONFLICT(field_id,record_id) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at',(definition['id'],record_id,canonical(value),now()))

def save_field(repo,p):
    require(repo.one('SELECT id FROM projects WHERE id=?',(p.get('project_id'),)),'Choose a project.')
    require(p.get('target_kind') in TARGETS,'Choose where this field belongs.')
    require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,39}',p.get('field_key','')),'Export name must start with a letter and use up to 40 letters, numbers, or underscores.')
    require(str(p.get('label','')).strip(),'Enter a field label.')
    require(p.get('data_type') in ('text','number','date','choice','multiple_choice'),'Choose a supported field type.')
    options=p.get('options',[])
    require(isinstance(options,list) and all(isinstance(x,str) and x.strip() for x in options) and len(options)==len(set(options)),'Choice options must be distinct, nonempty text.')
    if p['data_type'] in ('choice','multiple_choice'):require(options,'Add at least one choice.')
    else:options=[]
    identifier=p.get('id') or uid();old=repo.one('SELECT * FROM research_fields WHERE id=?',(identifier,))
    data={k:p[k] for k in ['project_id','target_kind','field_key','label','data_type']};data.update(options_json=canonical(options),updated_at=now())
    with repo.transaction():
        if old:
            require(all(old[k]==p[k] for k in ['project_id','target_kind','field_key','data_type']),'Project, location, export name, and field type cannot change. Create a new field instead.')
            for row in repo.rows('SELECT * FROM research_values WHERE field_id=?',(identifier,)):
                used=json.loads(row['value_json']);used=used if isinstance(used,list) else [used]
                if old['data_type'] in ('choice','multiple_choice'):require(all(x in options for x in used),'An option in use cannot be removed.')
            repo.db.execute('UPDATE research_fields SET '+','.join(k+'=?' for k in data)+' WHERE id=?',(*data.values(),identifier))
        else:repo.insert('research_fields',id=identifier,created_at=now(),**data)
    return {'id':identifier}

def permit(repo,project_id,codebook_id):
    require(repo.one('SELECT id FROM projects WHERE id=?',(project_id,)),'Select a project.')
    require(repo.one('SELECT id FROM codebook_versions WHERE id=?',(codebook_id,)),'Unknown codebook version.')
    with repo.transaction():repo.db.execute('INSERT OR IGNORE INTO project_codebooks VALUES (?,?,0)',(project_id,codebook_id))
    return {'ok':True}

def save_relationship(repo,p):
    kind=p['kind'];require(kind in ('affiliations','project_people','project_organizations'),'Unknown relationship.')
    fields=dict(p['fields']);identifier=fields.get('id') or p.get('new_id') or uid()
    with repo.transaction():
        for draft in p.get('related_records',[]):
            require(draft['kind'] in ('people','organizations'),'Only people and organizations can be linked here.')
            require(not repo.one(f"SELECT id FROM {draft['kind']} WHERE id=?",(draft['id'],)),'Linked draft already exists.')
            save_record(repo,draft['kind'],draft['fields'],new_id=draft['id'])
        if kind=='affiliations':
            old=repo.one('SELECT * FROM affiliations WHERE id=?',(identifier,))
            if old:require(all(old[k]==fields.get(k) for k in ('person_id','organization_id')),'Create a new affiliation to link different identities.')
            result=save_record(repo,kind,fields,new_id=identifier)
        else:result=save_membership(repo,kind,fields|{'id':identifier})
        for value in p.get('research_values',[]):
            definition=repo.one('SELECT * FROM research_fields WHERE id=?',(value['field_id'],))
            require(definition and definition['target_kind']==kind and value.get('record_id')==result['id'],'Research value belongs to another relationship.')
            save_value(repo,definition,result['id'],value.get('value'))
    return result


def set_person_role(repo,p):
    require(p.get('role') in ('participant','guide'),'Choose Participant or Guide.')
    require(repo.one('SELECT id FROM people WHERE id=?',(p.get('id'),)),'Person does not exist.')
    with repo.transaction():
        repo.db.execute('UPDATE people SET role=?,updated_at=? WHERE id=?',(p['role'],now(),p['id']))
    return {'id':p['id']}
