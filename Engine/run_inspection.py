"""Read-only run summaries and original attempt artifacts for desktop inspection."""
import json
from common import require
import pricing,sync_identity,library_sync

TASKS='''SELECT t.*,b.block_label,b.full_text,rt.run_id,rt.dimension_id,rt.sequence target_sequence,
 d.dimension_key,d.name dimension_name,cb.version codebook_version,
 COALESCE(pe.display_name,sp.label) participant,sp.person_id,
 se.id session_id,se.title session_title,tx.id transcript_id,tx.title transcript_title,
 a.id assessment_id,a.outcome,a.origin,
 COALESCE(x.assignment_count,0) assignment_count,COALESCE(at.attempt_count,0) attempt_count
 FROM tasks t JOIN blocks b ON b.id=t.block_id JOIN speakers sp ON sp.id=b.speaker_id
 LEFT JOIN people pe ON pe.id=sp.person_id
 JOIN run_targets rt ON rt.id=t.run_target_id JOIN dimensions d ON d.id=rt.dimension_id
 JOIN codebook_versions cb ON cb.id=rt.codebook_version_id
 JOIN preparations pr ON pr.id=rt.preparation_id JOIN transcript_revisions tr ON tr.id=pr.transcript_revision_id
 JOIN transcripts tx ON tx.id=tr.transcript_id JOIN sessions se ON se.id=tx.session_id
 LEFT JOIN task_selections pick ON pick.task_id=t.id
 LEFT JOIN assessments a ON a.id=pick.assessment_id AND a.task_id=t.id
 LEFT JOIN (SELECT assessment_id,count(*) assignment_count FROM assignments GROUP BY assessment_id) x ON x.assessment_id=a.id
 LEFT JOIN (SELECT task_id,count(*) attempt_count FROM attempts WHERE kind='participant' GROUP BY task_id) at ON at.task_id=t.id
'''

def detail(repo,run_id):
    run=repo.one('SELECT * FROM runs WHERE id=?',(run_id,));require(run,'Unknown coding run.')
    folder=repo.root/'Runs'/run_id;manifest=folder/'Run Manifest.json'
    tasks=repo.rows(TASKS+' WHERE rt.run_id=? ORDER BY rt.sequence,t.input_order',(run_id,))
    valid=[t for t in tasks if t['status']=='Valid' and t['assessment_id'] is not None]
    summary={'total_assessments':len(tasks),'completed':sum(t['status']=='Valid' for t in tasks),
        'assessments_with_codes':sum(t['outcome']=='Codes Assigned' for t in valid),
        'total_assignments':sum(t['assignment_count'] for t in valid),
        'active':sum(t['status']=='Running' for t in tasks),'pending':sum(t['status']=='Pending' for t in tasks),
        'failed':sum(t['status'] in ('Request Failed','Validation Failed') for t in tasks)}
    return {'last_received_at':library_sync.setting(repo,'last_received_at'),'run':sync_identity.describe(repo,run),'summary':summary,
        'targets':repo.rows('''SELECT rt.*,d.name dimension_name,cb.version,tx.title transcript_title
          FROM run_targets rt JOIN dimensions d ON d.id=rt.dimension_id
          JOIN codebook_versions cb ON cb.id=rt.codebook_version_id JOIN preparations pr ON pr.id=rt.preparation_id
          JOIN transcript_revisions tr ON tr.id=pr.transcript_revision_id JOIN transcripts tx ON tx.id=tr.transcript_id
          WHERE rt.run_id=? ORDER BY rt.sequence''',(run_id,)),
        'tasks':tasks,'attempts':repo.rows('SELECT * FROM attempts WHERE run_id=? ORDER BY started_at,id',(run_id,)),
        'events':repo.rows('SELECT * FROM events WHERE run_id=? ORDER BY sequence DESC LIMIT 30',(run_id,)),
        'manifest':json.loads(manifest.read_text()) if manifest.exists() else None,
        'cost_estimate':pricing.display(repo,run_id),'folder':str(folder)}

def attempt_detail(repo,run_id,task_id,attempt_id):
    attempt=repo.one("SELECT * FROM attempts WHERE id=? AND run_id=? AND task_id=? AND kind='participant'",(attempt_id,run_id,task_id))
    require(attempt,'This attempt does not belong to the selected assessment and run.')
    def text_asset(key):
        return repo.read_asset(attempt[key]).decode('utf-8') if attempt[key] else None
    folder=(repo.root/attempt['runtime_relative_path']).resolve()
    require(folder.is_relative_to((repo.root/'Runs'/run_id).resolve()),'Saved attempt directory is outside this run.')
    return {'attempt':attempt,'raw_response':text_asset('raw_response_asset_id'),
        'diagnostics':text_asset('diagnostics_asset_id'),'folder':str(folder)}

def result_location(repo,run_id,assessment_id):
    row=repo.one('''SELECT * FROM (
      SELECT a.id,row_number() OVER(ORDER BY rt.sequence,t.input_order)-1 result_index
      FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id
      JOIN task_selections pick ON pick.task_id=t.id JOIN assessments a ON a.id=pick.assessment_id AND a.task_id=t.id
      WHERE rt.run_id=?) WHERE id=?''',(run_id,assessment_id))
    require(row,'This assessment is not the current result for this run.')
    return {'assessment_id':assessment_id,'page':row['result_index']//250,'result_index':row['result_index']}
