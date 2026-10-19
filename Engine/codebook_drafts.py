"""Mutable incomplete authoring; publication alone creates immutable versions."""
import json
from common import now,uid,canonical,require
FIELDS={'dimension_id','editor_mode','dimension_key','name','description','codebook_version','prompt_version','master_prompt','codes','preceding','following','ordering','codebook_document'}
def save(repo,request):
    value=request['request'];require(isinstance(value,dict),'Invalid codebook draft.')
    value={k:v for k,v in value.items() if k in FIELDS};dimension=value.get('dimension_id') or None
    if dimension:require(repo.one('SELECT id FROM dimensions WHERE id=? AND archived_at IS NULL',(dimension,)),'Restore this dimension before editing its draft.')
    title=value.get('name') or value.get('dimension_key') or 'Untitled dimension';stamp=now();did=request.get('id') or uid()
    with repo.transaction():
        previous=repo.one('SELECT * FROM codebook_drafts WHERE id=?',(did,))
        if previous:
            require(request.get('revision')==previous['revision'],'This draft changed in another editor. Reopen it to keep the newer edits.')
            revision=previous['revision']+1
            repo.db.execute('UPDATE codebook_drafts SET dimension_id=?,title=?,request_json=?,revision=?,updated_at=? WHERE id=?',(dimension,title,canonical(value),revision,stamp,did))
        else:
            require(not request.get('id'),'This draft no longer exists. Reopen Codebook Studio.')
            revision=1;repo.insert('codebook_drafts',id=did,dimension_id=dimension,title=title,request_json=canonical(value),revision=revision,created_at=stamp,updated_at=stamp)
    return {'id':did,'revision':revision,'updated_at':stamp}
def remove(repo,request):
    with repo.transaction():
        row=repo.one('SELECT * FROM codebook_drafts WHERE id=?',(request['id'],))
        require(row and row['revision']==request['revision'],'This draft changed. Reopen it before discarding.')
        repo.db.execute('DELETE FROM codebook_drafts WHERE id=?',(row['id'],))
    return {'ok':True}
def publish(repo,request):
    import codebooks
    with repo.transaction():
        row=repo.one('SELECT * FROM codebook_drafts WHERE id=?',(request['id'],))
        require(row and row['revision']==request['revision'],'This draft changed. Reopen it before creating a version.')
        result=codebooks.save(repo,json.loads(row['request_json']))
        repo.db.execute('DELETE FROM codebook_drafts WHERE id=?',(row['id'],))
    return result
