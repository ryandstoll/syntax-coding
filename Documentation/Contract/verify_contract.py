"""Executable synthetic relational examples, not a production application test.
Run: python3 verify_contract.py [--report PATH]
Only creates an in-memory SQLite database and an optional JSON report.
"""
import argparse, hashlib, json, sqlite3
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
NOW='2026-10-16T18:00:00.000Z'
db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
db.executescript((ROOT/'schema.sql').read_text())
checks=[]
def check(label,value):
    assert value,label
    checks.append(label)
def insert(table,**row):
    db.execute(f'INSERT INTO {table} ({",".join(row)}) VALUES ({",".join("?" for _ in row)})',tuple(row.values()))
def count(table,where='',args=()):
    return db.execute(f'SELECT count(*) FROM {table} '+where,args).fetchone()[0]
def rejects(label,fn):
    try: fn()
    except (sqlite3.IntegrityError,ValueError): checks.append(label)
    else: raise AssertionError(label)
def asset(text):
    h=hashlib.sha256(text.encode()).hexdigest()
    db.execute('INSERT OR IGNORE INTO assets VALUES (?,?,?,?,?,?)',(h,h,f'Assets/sha256/{h[:2]}/{h}',len(text.encode()),'text/plain',NOW))
    return h
insert('library',id='LIB',schema_version=3,created_at=NOW)
for pid in ['A','B']:
    insert('projects',id=pid,project_code=pid,name='Synthetic project '+pid,created_at=NOW,updated_at=NOW)
for pid in ['P1','P2','G1']:
    insert('people',id=pid,display_name='Synthetic '+pid,created_at=NOW,updated_at=NOW)
for oid in ['O1','O2']:
    insert('organizations',id=oid,organization_code=oid,name='Synthetic '+oid,created_at=NOW,updated_at=NOW)
for pid,person,role in [('A','P1','participant'),('B','P1','participant'),('A','P2','participant'),('A','G1','guide')]:
    insert('project_people',project_id=pid,person_id=person,project_person_code=pid+'-'+person,role=role)
for oid,role in [('O1','employer'),('O1','sponsor'),('O2','research partner')]:
    insert('project_organizations',id=oid+role,project_id='A',organization_id=oid,role=role)
insert('affiliations',id='AF1',person_id='P1',organization_id='O1',role='employee',starts_on='2025-01-01',ends_on='2026-09-01')
insert('affiliations',id='AF2',person_id='P1',organization_id='O2',role='employee',starts_on='2026-09-02')
for typ in ['Coaching','Follow-up']: insert('session_types',id=typ,name=typ)
master='SYNTHETIC contract fixture. Full example prompt.\n'
focal_parts=['I chose 🧭 to act.  ','I asked for help.\n','I tried again.']
focal=''.join(focal_parts)
for si in range(1,5):
    session=f'S{si}';tr=f'T{si}';rev=f'TR{si}';prep=f'PR{si}';person='P1' if si<4 else 'P2'
    insert('sessions',id=session,session_code=session,title='Synthetic '+session,session_type_id='Coaching' if si<4 else 'Follow-up',occurred_on=f'2026-09-{si:02d}',created_at=NOW,updated_at=NOW)
    insert('project_sessions',project_id='A',session_id=session)
    for p,role in [(person,'participant'),('G1','guide')]:
        insert('session_people',session_id=session,person_id=p,role=role,participant_session_number=(si if si<4 else 1) if role=='participant' else None)
    insert('transcripts',id=tr,session_id=session,transcript_code=tr,title='Synthetic '+tr,source_application='synthetic',source_namespace='fixture',source_external_id=tr,created_at=NOW)
    source=asset('Synthetic source '+tr)
    insert('transcript_revisions',id=rev,transcript_id=tr,revision_number=1,source_asset_id=source,source_content_sha256=source,source_format='synthetic',import_adapter='fixture',adapter_version='1',created_at=NOW)
    db.execute('UPDATE transcripts SET current_revision_id=? WHERE id=?',(rev,tr))
    for p,role in [(person,'participant'),('G1','guide')]:
        insert('speakers',id=rev+p,transcript_revision_id=rev,source_speaker_id=p,label=p,role=role,person_id=p)
    insert('preparations',id=prep,transcript_revision_id=rev,revision_number=1,source_transcript_id=tr,engine_id='synthetic',engine_version='1',engine_sha256=asset('engine'),configuration_json='{}',content_sha256=asset('prep '+prep),manifest_asset_id=asset('manifest '+prep),integrity_status='valid',created_at=NOW)
    for bi in range(1,9):
        block=prep+f'B{bi:03d}';part=person if bi%2==0 else 'G1';text=focal if bi%2==0 else 'What happened?'
        passage=rev+f'PASS{bi}'
        insert('passages',id=passage,transcript_revision_id=rev,sequence=bi,speaker_id=rev+part,source_turn_id=passage,full_text=text,recording_link=0)
        insert('blocks',id=block,preparation_id=prep,block_label=f'B{bi:03d}',sequence=bi,speaker_id=rev+part,full_text=text)
        insert('block_sources',block_id=block,ordinal=1,passage_id=passage,passage_start=0,passage_end=len(text),block_start=0,block_end=len(text))
        if bi%2==0:
            start=0
            for n,piece in enumerate(focal_parts,1):
                insert('sentences',id=block+f'S{n:03d}',block_id=block,sentence_label=f'S{n:03d}',sequence=n,full_text=piece,start_character=start,end_character=start+len(piece));start+=len(piece)
for dim in ['LOC','AGY']:
    cb=dim+'CB';prompt=dim+'P'
    insert('dimensions',id=dim,dimension_key=dim,name='Synthetic '+dim,created_at=NOW)
    insert('codebook_versions',id=cb,dimension_id=dim,version='synthetic-1',document_asset_id=asset('codebook '+dim),content_sha256=asset('codebook '+dim),created_at=NOW)
    insert('codes',id=dim+'C',codebook_version_id=cb,code_key='EXAMPLE',sequence=1,label='Example',definition='Synthetic definition')
    insert('prompt_versions',id=prompt,codebook_version_id=cb,version='P1',master_prompt_asset_id=asset(master+dim),prompt_sha256=asset(master+dim),schema_json='{}',schema_sha256=asset('{}'),assignment_order_json='["source","code","remainder"]',compatible_method_json='{"preceding":1,"following":0}',created_at=NOW)
    insert('project_codebooks',project_id='A',codebook_version_id=cb,is_default=1)
    for effort in (['high','low'] if dim=='LOC' else ['high']):
        insert('configurations',id=dim+effort,name=dim+' '+effort,version=1,prompt_version_id=prompt,provider='codex_chatgpt',mechanism='fresh_exec',requested_model='gpt-6.1-sol',reasoning_effort=effort,method_json='{"preceding_blocks":1,"following_blocks":0}',execution_json='{}',content_sha256=asset(dim+effort),created_at=NOW)
def run(rid,concurrency=8,kind='coding',condition=None,repetition=1,rerun=None,manual=False):
    insert('runs',id=rid,project_id='A',name=rid,kind=kind,execution_mode='manual' if manual else 'model',experiment_condition_id=condition,repetition=repetition,rerun_of_id=rerun,concurrency=concurrency,configuration_snapshot_json='{}',state='completed',created_at=NOW)
def target(rid,si,dim,effort='high',fail_last=False,manual=False):
    tid=f'{rid}-T{si}-{dim}';prep=f'PR{si}'
    insert('run_targets',id=tid,run_id=rid,sequence=count('run_targets','WHERE run_id=?',(rid,))+1,preparation_id=prep,configuration_id=None if manual else dim+effort,dimension_id=dim,codebook_version_id=dim+'CB')
    for fi,bi in enumerate([2,4,6,8],1):
        task=tid+f'-F{fi}';block=prep+f'B{bi:03d}';input_text=f'T{si}\n{block}\n{focal}'
        request=master+dim+'\n\n'+input_text
        request_asset=asset(request)
        failure=fail_last and fi==4
        insert('tasks',id=task,run_target_id=tid,block_id=block,input_order=fi,input_text_asset_id=None if manual else asset(input_text),complete_request_asset_id=None if manual else request_asset,request_sha256=None if manual else request_asset,status='Validation Failed' if failure else 'Valid')
        insert('task_context',task_id=task,block_id=prep+f'B{bi-1:03d}',position=-1)
        aid=task+'-A'
        if not manual:
            insert('attempts',id=aid,run_id=rid,task_id=task,kind='participant',number=1,session_id=aid+'-SESSION',runtime_relative_path='Runs/'+rid+'/Attempts/'+aid,dispatch_at=NOW,started_at=NOW,finished_at=NOW,duration_seconds=1,exit_status=0,state='validation_failed' if failure else 'valid',raw_response_asset_id=asset('synthetic final '+task))
        if failure: continue
        assessment=task+'-ASSESS';outcome='Codes Assigned' if fi<=2 else 'No Applicable Code' if fi==3 else 'Insufficient Evidence'
        insert('assessments',id=assessment,task_id=task,attempt_id=None if manual else aid,origin='manual' if manual else 'model',outcome=outcome,author='fixture' if manual else None,created_at=NOW)
        if fi<=2:
            for ordinal,sentnum in enumerate(([1,3] if fi==1 else [2]),1):
                asg=assessment+f'-C{ordinal}'
                insert('assignments',id=asg,assessment_id=assessment,ordinal=ordinal,code_id=dim+'C')
                insert('assignment_sentences',assignment_id=asg,sentence_id=block+f'S{sentnum:03d}',ordinal=1)
        insert('task_selections',task_id=task,assessment_id=assessment,selected_at=NOW,selected_by='fixture')
    return tid
# Case 1: same participant over three sessions, two dimensions, four focal blocks each.
run('R1')
for si in [1,2,3]:
    for dim in ['LOC','AGY']:
        tid=target('R1',si,dim)
        insert('result_selections',project_id='A',transcript_id=f'T{si}',dimension_id=dim,run_target_id=tid,selected_at=NOW,selected_by='first run')
check('One participant across three sessions',count('session_people',"WHERE person_id='P1' AND role='participant'")==3)
check('Case 1: 6 targets and 24 tasks',count('run_targets',"WHERE run_id='R1'")==6 and count('tasks',"WHERE run_target_id LIKE 'R1-%'")==24)
check('Participant can belong to multiple projects',count('project_people',"WHERE person_id='P1'")==2)
check('Project can involve multiple organizations and roles',count('project_organizations',"WHERE project_id='A'")==3)
# Case 2: batch across participants, mixed session types, shared N>8.
run('BATCH',16)
for si in [1,2,3,4]:
    for dim in ['LOC','AGY']:
        tid=target('BATCH',si,dim)
        if si==4:insert('result_selections',project_id='A',transcript_id='T4',dimension_id=dim,run_target_id=tid,selected_at=NOW,selected_by='first run')
check('Case 2: 8 targets and 32 tasks',count('run_targets',"WHERE run_id='BATCH'")==8 and count('tasks',"WHERE run_target_id LIKE 'BATCH-%'")==32)
check('Concurrency 16 accepted without cap eight',db.execute("SELECT concurrency FROM runs WHERE id='BATCH'").fetchone()[0]==16)
check('Mixed session types are session-level',count('sessions',"WHERE session_type_id='Follow-up'")==1 and count('sessions',"WHERE session_type_id='Coaching'")==3)
# Case 3: changed effort, same exact source/request bytes, preserved earlier result.
run('LOW',8,rerun='R1');low=target('LOW',1,'LOC','low',fail_last=True)
check('Case 3: four new tasks with independent identities',count('tasks',"WHERE run_target_id=?",(low,))==4)
check('Rerun initially does not replace selected high results',db.execute("SELECT run_target_id FROM result_selections WHERE transcript_id='T1' AND dimension_id='LOC'").fetchone()[0]=='R1-T1-LOC')
check('Same prompt/input bytes across reasoning conditions',db.execute("SELECT request_sha256 FROM tasks WHERE id='R1-T1-LOC-F1'").fetchone()[0]==db.execute("SELECT request_sha256 FROM tasks WHERE id='LOW-T1-LOC-F1'").fetchone()[0])
def select_target(project,tr,dim,tid):
    match=db.execute('SELECT r.project_id,tr.transcript_id,t.dimension_id FROM run_targets t JOIN runs r ON r.id=t.run_id JOIN preparations p ON p.id=t.preparation_id JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id WHERE t.id=?',(tid,)).fetchone()
    if not match or tuple(match)!=(project,tr,dim):raise ValueError('Selection mismatch')
    db.execute('UPDATE result_selections SET run_target_id=?,selected_at=?,selected_by=? WHERE project_id=? AND transcript_id=? AND dimension_id=?',(tid,NOW,'explicit switch',project,tr,dim))
rejects('Wrong-transcript result selection rejected by reference guard',lambda:select_target('A','T2','LOC',low))
select_target('A','T1','LOC',low)
check('Switch preserves missing task instead of falling back',count('assessments','WHERE task_id IN (SELECT id FROM tasks WHERE run_target_id=?)',(low,))==3)
check('Invalid response has no fabricated assessment',count('assessments',"WHERE task_id='LOW-T1-LOC-F4'")==0)
check('Previous high result retained',count('assessments',"WHERE task_id LIKE 'R1-T1-LOC-%'")==4)
# Case 4: same preparations/codebook, two conditions and two repetitions.
insert('experiments',id='E1',project_id='A',name='Synthetic comparison',design_json='{}',frozen_at=NOW,created_at=NOW)
for effort,n in [('high',8),('low',16)]:
    condition='E1-'+effort
    insert('experiment_conditions',id=condition,experiment_id='E1',name=effort,sequence=1 if effort=='high' else 2,configuration_id='LOC'+effort,concurrency=n)
    for repetition in [1,2]:
        rid=condition+'-'+str(repetition);run(rid,n,'experiment',condition,repetition)
        for si in [1,2]:target(rid,si,'LOC',effort)
check('Case 4: four condition-runs and 32 tasks',count('runs',"WHERE kind='experiment'")==4 and count('tasks',"WHERE run_target_id LIKE 'E1-%'")==32)
check('Experiments do not change ordinary result selections',count('result_selections',"WHERE run_target_id LIKE 'E1-%'")==0)
check('Selected set has 31 assessments, including explicit rerun gap',db.execute('SELECT count(*) FROM result_selections r JOIN tasks t ON t.run_target_id=r.run_target_id JOIN task_selections s ON s.task_id=t.id').fetchone()[0]==31)
# New source/preparation revision retains original snapshots and selections.
old_revision=dict(db.execute("SELECT * FROM transcript_revisions WHERE id='TR1'").fetchone())
new_revision={**old_revision,'id':'TR1v2','revision_number':2,'source_asset_id':asset('edited source T1'),'source_content_sha256':asset('edited source T1')}
insert('transcript_revisions',**new_revision)
for speaker in db.execute("SELECT * FROM speakers WHERE transcript_revision_id='TR1'").fetchall():
    row=dict(speaker);row['id']=row['id'].replace('TR1','TR1v2',1);row['transcript_revision_id']='TR1v2';insert('speakers',**row)
old_prep=dict(db.execute("SELECT * FROM preparations WHERE id='PR1'").fetchone())
insert('preparations',**{**old_prep,'id':'PR1v2','transcript_revision_id':'TR1v2','revision_number':1,'source_transcript_id':'T1','content_sha256':asset('edited prep T1'),'manifest_asset_id':asset('edited manifest T1')})
for block in db.execute("SELECT * FROM blocks WHERE preparation_id='PR1' ORDER BY sequence").fetchall():
    old=dict(block);newid=old['id'].replace('PR1','PR1v2',1);is_focal=old['sequence']%2==0
    parts=['I decided 🧭 to act.  ',focal_parts[1],focal_parts[2]] if is_focal else [old['full_text']]
    text=''.join(parts);speaker=old['speaker_id'].replace('TR1','TR1v2',1);passage='TR1v2PASS'+str(old['sequence'])
    insert('passages',id=passage,transcript_revision_id='TR1v2',sequence=old['sequence'],speaker_id=speaker,source_turn_id=passage,full_text=text,recording_link=0)
    insert('blocks',**{**old,'id':newid,'preparation_id':'PR1v2','speaker_id':speaker,'full_text':text})
    insert('block_sources',block_id=newid,ordinal=1,passage_id=passage,passage_start=0,passage_end=len(text),block_start=0,block_end=len(text))
    if is_focal:
        start=0
        for n,piece in enumerate(parts,1):
            insert('sentences',id=newid+f'S{n:03d}',block_id=newid,sentence_label=f'S{n:03d}',sequence=n,full_text=piece,start_character=start,end_character=start+len(piece));start+=len(piece)
db.execute("UPDATE transcripts SET current_revision_id='TR1v2' WHERE id='T1'")
check('Changed transcript has a new source/preparation, retaining old blocks',count('transcript_revisions',"WHERE transcript_id='T1'")==2 and db.execute("SELECT full_text FROM blocks WHERE id='PR1B002'").fetchone()[0]==focal)
check('New source does not silently switch selected coding preparation',db.execute("SELECT preparation_id FROM run_targets WHERE id=(SELECT run_target_id FROM result_selections WHERE transcript_id='T1' AND dimension_id='LOC')").fetchone()[0]=='PR1')

# Manual coding has no model invocation or request artifacts.
run('MANUAL',1,manual=True);target('MANUAL',1,'LOC',manual=True)
check('Independent manual coding has no model attempts',count('attempts',"WHERE run_id='MANUAL'")==0)
check('Manual target needs no execution configuration',db.execute("SELECT configuration_id FROM run_targets WHERE run_id='MANUAL'").fetchone()[0] is None)
# Supporting evidence is resolved with code-point offsets, retaining whitespace.
rows=db.execute("SELECT * FROM sentences WHERE block_id='PR1B002' ORDER BY sequence").fetchall()
check('Unicode sentence partition reproduces exact focal text',''.join(r['full_text'] for r in rows)==focal)
check('Code-point spans recover exact text including emoji/whitespace',all(focal[r['start_character']:r['end_character']]==r['full_text'] for r in rows))
selected=[rows[0],rows[2]];support='\n'.join(focal[r['start_character']:r['end_character']] for r in selected)
check('Nonadjacent evidence retains spans and omits intervening speech',support==focal_parts[0]+'\n'+focal_parts[2] and focal_parts[1] not in support)
check('Repeated code with distinct evidence retained',count('assignments',"WHERE assessment_id='R1-T1-LOC-F1-ASSESS'")==2)
rejects('Duplicate task identity rejected',lambda:db.execute("INSERT INTO tasks SELECT * FROM tasks WHERE id='R1-T1-LOC-F1'"))
rejects('Duplicate CLI session identity rejected',lambda:db.execute("UPDATE attempts SET session_id='R1-T1-LOC-F1-A-SESSION' WHERE id='LOW-T1-LOC-F1-A'"))
rejects('Failure cannot be an assessment outcome',lambda:db.execute("UPDATE assessments SET outcome='Request Failed' WHERE id='R1-T1-LOC-F1-ASSESS'"))
rejects('Foreign-key evidence reference rejected',lambda:insert('assignment_sentences',assignment_id='missing',sentence_id='PR1B002S001',ordinal=1))
check('No SQL foreign-key violations',db.execute('PRAGMA foreign_key_check').fetchall()==[])
check('SQLite integrity check passes',db.execute('PRAGMA integrity_check').fetchone()[0]=='ok')
# Contract metadata and column names are mechanically unambiguous.
contract=json.loads((ROOT/'Export Contract.json').read_text());tables={t['name']:t for t in contract['tables']}
check('Export has no mandatory aggregate tables',contract['default_aggregates']==[])
for name,t in tables.items():
    names=[c['name'] for c in t['columns']]
    check(name+': unique columns and defined primary key',len(names)==len(set(names)) and set(t['primary_key'])<=set(names))
    for fk in t['foreign_keys']:
        assert fk['column'] in names and fk['table'] in tables
        assert fk['target_column'] in [c['name'] for c in tables[fk['table']]['columns']]
check('All export foreign-key declarations resolve',True)
check('No four-field usage double counting',{'cached_input_tokens','reasoning_tokens'}<=set(c['name'] for c in tables['Attempts']['columns']))
parser=argparse.ArgumentParser();parser.add_argument('--report',type=Path);args=parser.parse_args()
report={'contract_version':'1.1','verified_at':datetime.now(timezone.utc).isoformat(),'status':'passed','checks':checks,'check_count':len(checks),'sqlite_tables':count('sqlite_master',"WHERE type='table' AND name NOT LIKE 'sqlite_%'"),'export_tables':len(tables),'synthetic_only':True,'live_model_requests':0,'limitations':['Reference schema/examples only; not production service tests','No real import/XLSX/SPSS roundtrip performed','No live model/concurrency/isolation or migration test performed']}
if args.report:args.report.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'passed','checks':len(checks),'tables':report['sqlite_tables'],'export_tables':len(tables),'live_model_requests':0}))
