"""Evidence-linked selected results. No model interpretations or approval gate."""
import json
from common import now,uid,canonical,require,spans_text
from planning import task_data
from validation import validate
TASK_BASE='''FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id
 JOIN runs r ON r.id=rt.run_id JOIN blocks b ON b.id=t.block_id
 JOIN speakers sp ON sp.id=b.speaker_id JOIN preparations p ON p.id=rt.preparation_id
 JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id JOIN transcripts tx ON tx.id=tr.transcript_id
 LEFT JOIN task_selections pick ON pick.task_id=t.id'''
BASE=TASK_BASE+''' JOIN assessments a ON a.id=pick.assessment_id AND a.task_id=t.id
 LEFT JOIN people pe ON pe.id=sp.person_id JOIN sessions se ON se.id=tx.session_id
 JOIN dimensions d ON d.id=rt.dimension_id JOIN codebook_versions cb ON cb.id=rt.codebook_version_id
 LEFT JOIN configurations c ON c.id=rt.configuration_id'''

def selected_where(filters):
    # Exports use TASK_BASE alone to retain pending and failed tasks in the same scope.
    conditions=[];args=[]
    if not filters.get('run_id'):
        conditions.append('EXISTS(SELECT 1 FROM result_selections rs WHERE rs.project_id=r.project_id AND rs.transcript_id=tx.id AND rs.dimension_id=rt.dimension_id AND rs.run_target_id=rt.id)')
    for key,col in [('project_id','r.project_id'),('person_id','sp.person_id'),('session_id','tx.session_id'),('dimension_id','rt.dimension_id'),('run_id','r.id'),('codebook_version_id','rt.codebook_version_id')]:
        if filters.get(key):conditions.append(col+'=?');args.append(filters[key])
    if filters.get('code_id'):conditions.append('EXISTS(SELECT 1 FROM assignments code_match WHERE code_match.assessment_id=pick.assessment_id AND code_match.code_id=?)');args.append(filters['code_id'])
    if filters.get('query'):conditions.append('(b.full_text LIKE ? OR tx.title LIKE ?)');args.extend(['%'+filters['query']+'%']*2)
    return ' WHERE '+' AND '.join(conditions),args

def listing(repo,filters=None,offset=0,limit=250):
    filters=filters or {};where,args=selected_where(filters)
    sql='''SELECT a.*,b.block_label,b.full_text,pe.display_name participant,se.title session_title,se.id session_id,se.occurred_on,d.name dimension_name,d.dimension_key,cb.version codebook_version,tx.id transcript_id,tx.title transcript_title,rt.run_id,rt.id run_target_id,p.id preparation_id,tr.id transcript_revision_id,r.project_id,c.requested_model,c.reasoning_effort,
    (SELECT count(*) FROM assignments x WHERE x.assessment_id=a.id) assignment_count,
    (SELECT count(DISTINCT code_id) FROM assignments x WHERE x.assessment_id=a.id) distinct_code_count '''+BASE+where+' ORDER BY r.created_at,rt.sequence,t.input_order LIMIT ? OFFSET ?'
    rows=repo.rows(sql,(*args,min(int(limit),1000),int(offset)))
    return {'rows':rows,'total':repo.one('SELECT count(*) n '+BASE+where,args)['n']}

def assessment_data(repo,assessment_id):
    a=repo.one('SELECT * FROM assessments WHERE id=?',(assessment_id,));require(a,'Assessment not found.');t=task_data(repo,a['task_id'])
    assignments=repo.rows('SELECT x.*,c.code_key,c.label FROM assignments x JOIN codes c ON c.id=x.code_id WHERE x.assessment_id=? ORDER BY x.ordinal',(assessment_id,))
    for x in assignments:
        ss=repo.rows('SELECT s.*,e.ordinal evidence_order FROM assignment_sentences e JOIN sentences s ON s.id=e.sentence_id WHERE e.assignment_id=? ORDER BY e.ordinal',(x['id'],))
        x['sentences']=ss;x['supporting_text']=spans_text(t['full_text'],ss)
    # Reading the managed request verifies its checksum even for exports and recovery.
    request=repo.read_asset(t['complete_request_asset_id']).decode('utf-8') if t['complete_request_asset_id'] else None
    return {'assessment':a,'task':t,'assignments':assignments,'request':request}

def detail(repo,assessment_id):
    data=assessment_data(repo,assessment_id)
    t=data['task']
    context=repo.rows('SELECT tc.position,b.block_label,b.full_text,s.label speaker_label,s.role FROM task_context tc JOIN blocks b ON b.id=tc.block_id JOIN speakers s ON s.id=b.speaker_id WHERE task_id=? ORDER BY tc.position',(t['id'],))
    return data|{'context':context,'annotations':repo.rows('SELECT * FROM annotations WHERE task_id=? ORDER BY created_at',(t['id'],)),'history':repo.rows('SELECT id,origin,outcome,author,change_reason,created_at FROM assessments WHERE task_id=? ORDER BY created_at',(t['id'],))}

def assignments_list(repo,filters,offset=0,limit=250):
    where,args=selected_where(filters)
    join=BASE+' JOIN assignments x ON x.assessment_id=a.id JOIN codes co ON co.id=x.code_id'
    values=repo.rows('SELECT x.*,a.id assessment_id,b.block_label,b.full_text,pe.display_name participant,se.title session_title,co.code_key,d.dimension_key,cb.version codebook_version '+join+where+' ORDER BY r.created_at,rt.sequence,t.input_order,x.ordinal LIMIT ? OFFSET ?',(*args,min(int(limit),1000),int(offset)))
    for x in values:
        x['sentences']=repo.rows('SELECT s.* FROM assignment_sentences e JOIN sentences s ON s.id=e.sentence_id WHERE e.assignment_id=? ORDER BY e.ordinal',(x['id'],));x['supporting_text']=spans_text(x['full_text'],x['sentences'])
    return {'rows':values,'total':repo.one('SELECT count(*) n '+join+where,args)['n']}

def descriptives(repo,filters):
    where,args=selected_where(filters)
    outcomes=repo.rows('SELECT a.outcome,count(*) n '+BASE+where+' GROUP BY a.outcome',args)
    freq=repo.rows('SELECT co.id,d.dimension_key,cb.version codebook_version,co.code_key,count(*) assignment_count,count(DISTINCT a.id) response_count '+BASE+' JOIN assignments x ON x.assessment_id=a.id JOIN codes co ON co.id=x.code_id'+where+' GROUP BY co.id ORDER BY count(DISTINCT a.id) DESC,co.sequence',args)
    return {'outcomes':outcomes,'codes':freq,'assessment_count':sum(r['n'] for r in outcomes),'assignment_count':sum(r['assignment_count'] for r in freq)}

def assessment_payload(data):
    assignments=[{'code':a['code_key'],'source_sentence_ids':[s['sentence_label'] for s in a['sentences']]}
                 for a in data['assignments']]
    return data['task']['expected']|{'outcome':data['assessment']['outcome'],'assignments':assignments}

def validate_response(task,text):
    # Only manual tasks can lack a frozen prompt and assignment ordering.
    require(task['assignment_order_json'] or not task['configuration_id'],'Missing frozen assignment ordering.')
    ordering=json.loads(task['assignment_order_json'])['rule'] if task['assignment_order_json'] else 'returned'
    return validate(text,task['expected'],task['sentences'],[c['code_key'] for c in task['codes']],ordering)

def verify_assessment(repo,data,*,check_original):
    task=data['task']
    require(all(s['block_id']==task['block_id'] for a in data['assignments'] for s in a['sentences']),
            'Assessment evidence belongs to another response block.')
    saved=canonical(assessment_payload(data))
    validate_response(task,saved)
    if check_original:
        attempt_id=data['assessment']['attempt_id']
        attempt=repo.one('SELECT raw_response_asset_id FROM attempts WHERE id=? AND task_id=?',(attempt_id,task['id']))
        require(attempt and attempt['raw_response_asset_id'],'Model assessment has no original response for this task.')
        original=validate_response(task,repo.read_asset(attempt['raw_response_asset_id']).decode('utf-8'))
        require(canonical(original)==saved,'Saved assessment differs from original response: '+attempt_id)

def accept(repo,task_id,obj,attempt_id=None,origin='model',parent_id=None,author=None,reason=None):
    return accept_response(repo,task_id,canonical(obj),attempt_id,origin,parent_id,author,reason)

def accept_response(repo,task_id,text,attempt_id=None,origin='model',parent_id=None,author=None,reason=None):
    t=task_data(repo,task_id)
    validated=validate_response(t,text)
    if parent_id:require(repo.one('SELECT id FROM assessments WHERE id=? AND task_id=?',(parent_id,task_id)),'Cannot revise an assessment from another task.')
    if origin!='model':require(author,'Identify the author of a manual assessment.')
    aid=uid();stamp=now()
    with repo.transaction():
        repo.insert('assessments',id=aid,task_id=task_id,attempt_id=attempt_id,origin=origin,parent_assessment_id=parent_id,outcome=validated['outcome'],author=author,change_reason=reason,created_at=stamp)
        for i,a in enumerate(validated['assignments'],1):
            xid=uid();code=next(c for c in t['codes'] if c['code_key']==a['code']);repo.insert('assignments',id=xid,assessment_id=aid,ordinal=i,code_id=code['id'])
            for j,s in enumerate(a['source_sentence_ids'],1):repo.insert('assignment_sentences',assignment_id=xid,sentence_id=next(x['id'] for x in t['sentences'] if x['sentence_label']==s),ordinal=j)
        repo.db.execute('INSERT OR REPLACE INTO task_selections VALUES (?,?,?,?)',(task_id,aid,stamp,author or 'model'))
        if origin=='model' or repo.one('SELECT execution_mode FROM runs WHERE id=?',(t['run_id'],))['execution_mode']=='manual':repo.db.execute("UPDATE tasks SET status='Valid',status_reason=NULL WHERE id=?",(task_id,))
    return aid

def select_target(repo,target_id):
    t=repo.one('SELECT rt.*,r.project_id,tr.transcript_id FROM run_targets rt JOIN runs r ON r.id=rt.run_id JOIN preparations p ON p.id=rt.preparation_id JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id WHERE rt.id=?',(target_id,));require(t,'Unknown result target.')
    with repo.transaction():repo.db.execute('INSERT OR REPLACE INTO result_selections VALUES (?,?,?,?,?,?)',(t['project_id'],t['transcript_id'],t['dimension_id'],target_id,now(),'user'))
    repo.event('result_selected',t['run_id'],target_id=target_id);return {'ok':True}
def select_first(repo,run_id):
    run=repo.one('SELECT * FROM runs WHERE id=?',(run_id,));plan=json.loads(run['configuration_snapshot_json'])
    if run['kind']=='experiment':return
    for target in repo.rows('SELECT rt.*,tr.transcript_id FROM run_targets rt JOIN preparations p ON p.id=rt.preparation_id JOIN transcript_revisions tr ON tr.id=p.transcript_revision_id WHERE rt.run_id=?',(run_id,)):
        existing=repo.one('SELECT * FROM result_selections WHERE project_id=? AND transcript_id=? AND dimension_id=?',(run['project_id'],target['transcript_id'],target['dimension_id']))
        has=repo.one('SELECT a.id FROM assessments a JOIN tasks t ON t.id=a.task_id WHERE t.run_target_id=? LIMIT 1',(target['id'],))
        if has and (not existing or plan.get('use_rerun_results')):select_target(repo,target['id'])
