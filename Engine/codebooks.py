"""Immutable dimension/codebook/prompt versions, with exact prompt preservation."""
import json,re
from common import now,uid,digest,canonical,require
from coding_contract import LEGACY,CURRENT,prompt_contract,schema_contract
OUTCOMES=['Codes Assigned','No Applicable Code','Insufficient Evidence']
def output_schema(dimension,version,codes,contract=LEGACY):
    schema={'type':'object','additionalProperties':False,'required':['transcript_id','focal_block_id','dimension_id','codebook_version','outcome','assignments'],'properties':{'transcript_id':{'type':'string'},'focal_block_id':{'type':'string'},'dimension_id':{'type':'string','enum':[dimension]},'codebook_version':{'type':'string','enum':[version]},'outcome':{'type':'string','enum':OUTCOMES},'assignments':{'type':'array','items':{'type':'object','additionalProperties':False,'required':['code','source_sentence_ids'],'properties':{'code':{'type':'string','enum':codes},'source_sentence_ids':{'type':'array','minItems':1,'items':{'type':'string'}}}}}}}
    if contract==CURRENT:
        for key in ['transcript_id','focal_block_id']:
            schema['required'].remove(key);schema['properties'].pop(key)
    return schema
def inspect_prompt(text):
    def field(name):
        m=re.search(r'^'+re.escape(name)+r':\s*([^\r\n]+)',text,re.M);return m.group(1) if m else ''
    dim=field('Dimension ID');version=field('Codebook version');pv=field('Master prompt version')
    block=re.search(r'code must be one of:\s*\n((?:- [A-Z0-9_]+\r?\n)+)',text)
    keys=re.findall(r'^- ([A-Z0-9_]+)$',block.group(1),re.M) if block else []
    headings=list(re.finditer(r'^5\.\d+ ([A-Z0-9_]+)\r?$',text,re.M));definitions={}
    for i,h in enumerate(headings):definitions[h.group(1)]=text[h.end():headings[i+1].start() if i+1<len(headings) else text.find('\n6.',h.end()) if text.find('\n6.',h.end())>=0 else h.end()].strip()
    context=re.search(r'Context policy: preceding=(\d+); following=(\d+)',text)
    before,after=(int(context.group(1)),int(context.group(2))) if context else (1,0)
    return {'dimension_key':dim,'codebook_version':version,'prompt_version':pv,'master_prompt':text,'codes':[{'key':k,'label':k.replace('_',' ').capitalize(),'definition':definitions.get(k,'See the complete preserved codebook in the master prompt.')} for k in keys],'preceding':before,'following':after,'ordering':'source-code-remainder' if 'Sort assignments by:' in text and 'Their earliest supporting sentence.' in text else 'returned'}
def save(repo,request):
    require(all(k in request for k in ['dimension_key','codebook_version','prompt_version','master_prompt','codes']),'Complete the dimension, version, prompt and code fields before creating a version.')
    key=request['dimension_key'];name=request.get('name') or key;version=request['codebook_version'];pv=request['prompt_version'];master=request['master_prompt'];codes=request['codes'];stamp=now()
    require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]*',key),'Use a stable dimension key containing letters, digits, underscores, periods or hyphens.')
    require(version and pv and master and codes,'Codebook version, prompt version, complete prompt and codes are required.')
    keys=[c['key'] for c in codes];require(len(set(keys))==len(keys) and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]*',k) for k in keys),'Code identifiers must be nonempty and unique.')
    require(all(c.get('definition') for c in codes),'Every code needs a definition or a reference to its preserved full codebook.')
    require(all(re.search(r'(?<![A-Za-z0-9_])'+re.escape(k)+r'(?![A-Za-z0-9_])',master) for k in keys),'The complete prompt must include every code identifier and its codebook.')
    declared=inspect_prompt(master)
    for field,expected in [('dimension_key',key),('codebook_version',version),('prompt_version',pv)]:require(declared[field]==expected,'The complete prompt must declare matching Dimension ID, Codebook version and Master prompt version headers.')
    if declared['codes']:require([c['key'] for c in declared['codes']]==keys,'Code order differs from the prompt’s declared allowed codes.')
    method={'preceding':int(request.get('preceding',1)),'following':int(request.get('following',0))}
    require(min(method.values())>=0,'Context counts must be nonnegative.')
    require((method['preceding'],method['following'])==(declared['preceding'],declared['following']),'The context settings differ from the prompt’s declared method.')
    ordering=request.get('ordering','returned');require(ordering in ['returned','source-code-remainder'],'Unsupported assignment ordering.')
    mode=request.get('editor_mode')
    require(mode in (None,'new','duplicate','version'),'Unknown codebook editor mode.')
    parent=request.get('dimension_id')
    if mode=='version':require(parent,'A new version must identify its parent dimension.')
    if parent:
        dim=repo.one('SELECT * FROM dimensions WHERE id=?',(parent,));require(dim,'Unknown parent dimension.')
        require(dim['dimension_key']==key and dim['name']==name,'A new version must keep its parent dimension identity. Use Duplicate dimension to create a different dimension.')
    else:dim=repo.one('SELECT * FROM dimensions WHERE dimension_key=?',(key,))
    if mode in ('new','duplicate'):require(not dim,'This dimension key already exists. Choose a unique key for a new dimension, or create a version from the existing dimension.')
    require(not dim or not dim['archived_at'],'Restore this deleted dimension before adding versions.')
    codebook=repo.one('SELECT * FROM codebook_versions WHERE dimension_id=? AND version=?',(dim['id'],version)) if dim else None
    code_document=canonical({'codes':codes,'document':request.get('codebook_document',master)})
    with repo.transaction():
        if not dim:
            dim={'id':uid()};repo.insert('dimensions',id=dim['id'],dimension_key=key,name=name,description=request.get('description'),created_at=stamp)
        if codebook:
            previous=json.loads(repo.read_asset(codebook['document_asset_id']))
            def normalized(items):return [{k:c.get(k) or '' for k in ['key','label','definition','inclusion_rules','exclusion_rules','examples']} for c in items]
            require(normalized(previous['codes'])==normalized(codes),'A saved codebook version is immutable. Use a new codebook version.')
        else:
            codebook={'id':uid()};repo.insert('codebook_versions',id=codebook['id'],dimension_id=dim['id'],version=version,document_asset_id=repo.asset(code_document),content_sha256=digest(code_document),created_at=stamp)
            for i,c in enumerate(codes,1):repo.insert('codes',id=uid(),codebook_version_id=codebook['id'],code_key=c['key'],sequence=i,label=c.get('label') or c['key'],definition=c['definition'],inclusion_rules=c.get('inclusion_rules'),exclusion_rules=c.get('exclusion_rules'),examples=c.get('examples'))
        existing=repo.one('SELECT * FROM prompt_versions WHERE codebook_version_id=? AND version=?',(codebook['id'],pv))
        schema=canonical(output_schema(key,version,keys,prompt_contract(master)))
        if existing:require(existing['prompt_sha256']==digest(master) and existing['schema_json']==schema and json.loads(existing['compatible_method_json'])==method and json.loads(existing['assignment_order_json'])=={'rule':ordering},'A saved prompt version is immutable. Use a new prompt version.');prompt_id=existing['id']
        else:
            prompt_id=uid();repo.insert('prompt_versions',id=prompt_id,codebook_version_id=codebook['id'],version=pv,master_prompt_asset_id=repo.asset(master),prompt_sha256=digest(master),schema_json=schema,schema_sha256=digest(schema),assignment_order_json=canonical({'rule':ordering}),compatible_method_json=canonical(method),created_at=stamp)
    return {'dimension_id':dim['id'],'codebook_version_id':codebook['id'],'prompt_version_id':prompt_id}
def detail(repo,dimension_id):
    d=repo.one('SELECT * FROM dimensions WHERE id=?',(dimension_id,));require(d,'Unknown dimension.')
    versions=repo.rows('SELECT cb.*,pv.id prompt_id,pv.version prompt_version,pv.master_prompt_asset_id,pv.compatible_method_json,pv.assignment_order_json,pv.schema_json FROM codebook_versions cb JOIN prompt_versions pv ON pv.codebook_version_id=cb.id WHERE cb.dimension_id=? ORDER BY cb.created_at DESC,pv.created_at DESC',(dimension_id,))
    for v in versions:
        v['coding_contract']=schema_contract(v['schema_json']);v['codebook_version_id']=v['id'];v['id']=v['prompt_id'];v['master_prompt']=repo.read_asset(v.pop('master_prompt_asset_id')).decode('utf-8');v['codes']=repo.rows('SELECT * FROM codes WHERE codebook_version_id=? ORDER BY sequence',(v['codebook_version_id'],))
    return d|{'versions':versions}

def set_deleted(repo,dimension_id,deleted):
    require(repo.one('SELECT id FROM dimensions WHERE id=?',(dimension_id,)),'Unknown dimension.')
    with repo.transaction():
        repo.db.execute('UPDATE dimensions SET archived_at=? WHERE id=?',(now() if deleted else None,dimension_id))
    return {'dimension_id':dimension_id,'deleted':deleted}


def published_prompts(repo):
    rows=repo.rows('SELECT pv.id,pv.version prompt_version,pv.compatible_method_json,pv.schema_json,cb.id codebook_version_id,cb.version codebook_version,d.id dimension_id,d.dimension_key,d.name dimension_name FROM prompt_versions pv JOIN codebook_versions cb ON cb.id=pv.codebook_version_id JOIN dimensions d ON d.id=cb.dimension_id WHERE d.archived_at IS NULL ORDER BY d.name,cb.created_at DESC,pv.created_at DESC')
    return [row|{'coding_contract':schema_contract(row.pop('schema_json'))} for row in rows]
