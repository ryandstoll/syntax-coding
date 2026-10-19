"""Descriptive condition comparisons and exact paired-output agreement."""
import json
from pathlib import Path
from common import require,canonical,atomic,now

def detail(repo,eid):
    experiment=repo.one('SELECT * FROM experiments WHERE id=?',(eid,));require(experiment,'Unknown experiment.')
    rows=repo.rows('''SELECT r.*,ec.name condition_name,ec.sequence condition_sequence,
       (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id) total_assessments,
       (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND t.status='Valid') valid_count,
       (SELECT count(*) FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND t.status IN ('Request Failed','Validation Failed')) failed_count,
       (SELECT count(*) FROM assessments a JOIN task_selections ts ON ts.assessment_id=a.id JOIN tasks t ON t.id=ts.task_id JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id AND a.outcome='Codes Assigned') coded_count,
       (SELECT count(*) FROM assignments x JOIN task_selections ts ON ts.assessment_id=x.assessment_id JOIN tasks t ON t.id=ts.task_id JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=r.id) assignment_count
       FROM runs r JOIN experiment_conditions ec ON ec.id=r.experiment_condition_id WHERE ec.experiment_id=? ORDER BY ec.sequence,r.repetition''',(eid,))
    from pricing import raw_usage
    from datetime import datetime
    outputs={};comparisons=[]
    for run in rows:
        plan=json.loads(run['configuration_snapshot_json']);run.update(model=plan['model'],reasoning=plan['reasoning'],preceding=plan['preceding'],following=plan['following'])
        run['dimensions']=[dict(x) for x in repo.rows('SELECT DISTINCT d.dimension_key,cb.version codebook_version,pv.version prompt_version FROM run_targets rt JOIN dimensions d ON d.id=rt.dimension_id JOIN codebook_versions cb ON cb.id=rt.codebook_version_id JOIN configurations c ON c.id=rt.configuration_id JOIN prompt_versions pv ON pv.id=c.prompt_version_id WHERE rt.run_id=? ORDER BY d.dimension_key',(run['id'],))]
        attempts=repo.rows("SELECT * FROM attempts WHERE run_id=? AND kind='participant'",(run['id'],))
        run['elapsed_seconds']=(datetime.fromisoformat(run['finished_at'])-datetime.fromisoformat(run['started_at'])).total_seconds() if run['started_at'] and run['finished_at'] else None
        run['attempt_count']=len(attempts)
        for field in ['input_tokens','cached_input_tokens','output_tokens','reasoning_tokens']:
            values=[raw_usage(repo,a).get(field) for a in attempts]
            run[field]=sum(values) if values and all(v is not None for v in values) else None
        # Compare stored identifiers in two batched reads. Do not repeatedly load
        # full request/source assets while live progress refreshes large batches.
        selected=repo.rows('SELECT ts.assessment_id,a.outcome,t.block_id,rt.preparation_id,rt.dimension_id FROM task_selections ts JOIN assessments a ON a.id=ts.assessment_id JOIN tasks t ON t.id=ts.task_id JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=?',(run['id'],))
        evidence=repo.rows('SELECT x.id,x.assessment_id,c.code_key,s.sentence_label FROM assignments x JOIN codes c ON c.id=x.code_id JOIN assignment_sentences es ON es.assignment_id=x.id JOIN sentences s ON s.id=es.sentence_id JOIN task_selections ts ON ts.assessment_id=x.assessment_id JOIN tasks t ON t.id=ts.task_id JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? ORDER BY x.id,es.ordinal',(run['id'],))
        assignments={}
        for e in evidence:
            item=assignments.setdefault(e['assessment_id'],{}).setdefault(e['id'],{'code':e['code_key'],'sentences':[]})
            item['sentences'].append(e['sentence_label'])
        matched={}
        for a in selected:
            pairs=sorted((x['code'],tuple(x['sentences'])) for x in assignments.get(a['assessment_id'],{}).values())
            matched[(a['preparation_id'],a['block_id'],a['dimension_id'])]=(a['outcome'],pairs)
        outputs[run['id']]=matched
    for index,left in enumerate(rows):
        for right in rows[index+1:]:
            if left['repetition']!=right['repetition'] or left['experiment_condition_id']==right['experiment_condition_id']:continue
            a,b=outputs[left['id']],outputs[right['id']];common=a.keys()&b.keys()
            comparisons.append({'left_run_id':left['id'],'right_run_id':right['id'],'left_condition':left['condition_name'],'right_condition':right['condition_name'],'repetition':left['repetition'],'matched_assessments':len(common),'outcome_matches':sum(a[k][0]==b[k][0] for k in common),'code_set_matches':sum({x[0] for x in a[k][1]}=={x[0] for x in b[k][1]} for k in common),'exact_evidence_matches':sum(a[k]==b[k] for k in common),'unmatched_assessments':len(a.keys()^b.keys())})
    return {'experiment':experiment,'runs':rows,'comparisons':comparisons}

def export(repo,request):
    from exporting import export as export_run
    data=detail(repo,request['id']);destination=Path(request['destination']).expanduser().resolve()
    require(not destination.exists(),'Choose a new export folder. Existing exports are preserved.')
    destination.mkdir(parents=True)
    try:
        for run in data['runs']:export_run(repo,{'destination':str(destination/run['id']),'filters':{'run_id':run['id']}})
        atomic(destination/'Experiment.json',canonical(data['experiment']))
        for name,key in [('Condition Runs','runs'),('Paired Agreement','comparisons')]:atomic(destination/(name+'.jsonl'),''.join(canonical(row)+'\n' for row in data[key]))
        import csv
        for name,key in [('Condition Runs','runs'),('Paired Agreement','comparisons')]:
            rows=data[key]
            with (destination/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as file:
                if rows:
                    fields=list(rows[0]);writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader()
                    for row in rows:writer.writerow({k:canonical(v) if isinstance(v,(dict,list)) else ("'"+v if isinstance(v,str) and v[:1] in ('=','+','-','@') else v) for k,v in row.items()})
        atomic(destination/'Export Manifest.json',canonical({'version':1,'experiment_id':request['id'],'exported_at':now(),'run_ids':[r['id'] for r in data['runs']],'comparison':'same repetition; preparation/block/dimension identities; selected assessment outputs; not accuracy','run_exports':'each run folder contains relational JSONL/CSV/XLSX and its export manifest','selection_changed':False}))
        return {'path':str(destination),'runs':len(data['runs'])}
    except BaseException:
        atomic(destination/'INCOMPLETE.txt','Experiment export did not finish. Do not treat this folder as complete.');raise
