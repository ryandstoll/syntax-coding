"""Named setup versions. Applying one copies settings; frozen runs never change."""
import json
from common import now,uid,canonical,digest,require

def normalize(repo,request):
    prompts=request.get('prompt_ids',[])
    require(isinstance(prompts,list) and prompts and len(prompts)==len(set(prompts)),'Choose at least one prompt, once per dimension.')
    dimensions=set()
    for pid in prompts:
        p=repo.one('SELECT pv.*,cb.dimension_id,d.archived_at FROM prompt_versions pv JOIN codebook_versions cb ON cb.id=pv.codebook_version_id JOIN dimensions d ON d.id=cb.dimension_id WHERE pv.id=?',(pid,))
        require(p and not p['archived_at'],'Select an available published prompt version.')
        require(p['dimension_id'] not in dimensions,'Choose one prompt per dimension.');dimensions.add(p['dimension_id'])
        require(json.loads(p['compatible_method_json'])=={'preceding':request.get('preceding',1),'following':request.get('following',0)},'Context counts must match every selected prompt version.')
    for name,default,minimum in [('concurrency',8,1),('preceding',1,0),('following',0,0)]:
        value=request.get(name,default);require(type(value) is int and minimum<=value<=2**31-1,name.capitalize()+' must be '+('a positive' if minimum else 'a nonnegative')+' integer.')
    for key in ['model','reasoning']:
        require(isinstance(request.get(key),str) and request[key].strip(),'Enter an explicit '+key+'.')
    return {key:request.get(key,default) for key,default in [('prompt_ids',[]),('model',None),('reasoning',None),('concurrency',8),('preceding',1),('following',0)]}|{'provider':'codex_chatgpt','mechanism':'fresh-codex-exec','schema_enabled':True,'cache_strategy':'automatic-stable-context','retry_additional_attempts':2,'retry_delays_seconds':[10,30],'timeout_seconds':1800}

def save(repo,request):
    name=request.get('name','').strip();require(name,'Name this configuration.')
    settings=normalize(repo,request);h=digest(canonical(settings));pid=request.get('preset_id');stamp=now()
    with repo.transaction():
        if pid:
            preset=repo.one('SELECT * FROM configuration_presets WHERE id=?',(pid,));require(preset and not preset['archived_at'],'Choose an active configuration.')
            latest=repo.one('SELECT * FROM configuration_preset_versions WHERE preset_id=? ORDER BY version DESC LIMIT 1',(pid,))
            require(request.get('base_version_id')==latest['id'],'This configuration has a newer version. Reopen it before saving.')
            if latest['content_sha256']==h and preset['name']==name:return latest|{'preset_name':name}
            repo.db.execute('UPDATE configuration_presets SET name=? WHERE id=?',(name,pid));version=latest['version']+1
        else:
            pid=uid();version=1;repo.insert('configuration_presets',id=pid,name=name,created_at=stamp)
        row={'id':uid(),'preset_id':pid,'version':version,'settings_json':canonical(settings),'content_sha256':h,'created_at':stamp}
        repo.insert('configuration_preset_versions',**row)
    return row|{'preset_name':name}

def listing(repo,include_archived=False):
    return repo.rows('SELECT v.*,p.name preset_name,p.archived_at FROM configuration_preset_versions v JOIN configuration_presets p ON p.id=v.preset_id '+('' if include_archived else 'WHERE p.archived_at IS NULL ')+'ORDER BY p.name,v.version DESC')

def resolve(repo,version_id):
    row=repo.one('SELECT v.*,p.archived_at FROM configuration_preset_versions v JOIN configuration_presets p ON p.id=v.preset_id WHERE v.id=?',(version_id,))
    require(row and not row['archived_at'],'Choose an active configuration version.')
    settings=json.loads(row['settings_json']);require(digest(canonical(settings))==row['content_sha256'],'Configuration hash mismatch.');normalize(repo,settings)
    return settings

def archive(repo,preset_id,archived=True):
    require(repo.one('SELECT id FROM configuration_presets WHERE id=?',(preset_id,)),'Unknown configuration.')
    with repo.transaction():repo.db.execute('UPDATE configuration_presets SET archived_at=? WHERE id=?',(now() if archived else None,preset_id))
    return {'ok':True}
