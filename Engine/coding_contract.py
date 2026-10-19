"""Versioned wire contracts. Research linkage stays in the local task/attempt records."""
import json,re
from pathlib import Path
from common import require
LEGACY='syntax-assessment-v1'
CURRENT='syntax-assessment-v2'
IDENTITIES={LEGACY:{'transcript_id','focal_block_id','dimension_id','codebook_version'},CURRENT:{'dimension_id','codebook_version'}}
def prompt_contract(text):
    values=re.findall(r'^Coding contract: ([^\r\n]+)$',text,re.M)
    require(len(values)<=1,'Declare one Coding contract header.')
    value=values[0] if values else LEGACY
    require(value in IDENTITIES,'Unsupported coding contract: '+value)
    if value==CURRENT:
        require(not re.search(r'\b(?:transcript_id|focal_block_id)\b',text),'This prompt still names legacy output fields. Update its output specification for syntax-assessment-v2; save a new prompt version.')
    return value

def schema_contract(schema):
    value=json.loads(schema) if isinstance(schema,str) else schema
    for contract,ids in IDENTITIES.items():
        if set(value.get('required',[]))==ids|{'outcome','assignments'} and set(value.get('properties',{}))==ids|{'outcome','assignments'}:return contract
    raise ValueError('Unsupported frozen coding output schema.')

def expected_fields(expected):
    require(set(expected) in IDENTITIES.values(),'Unsupported assessment identity contract.')
    return set(expected)|{'outcome','assignments'}

def require_current(prompt):
    require(schema_contract(prompt['schema_json'])==CURRENT,
        'This prompt uses the previous request format. Create or select an updated prompt version in Codebook Studio before starting a new model run. Existing runs are retained.')

def working_directory(repo):
    import os
    base=os.environ.get('SYNTAX_CODER_CONTEXT_ROOT')
    return Path(base)/'empty' if base else repo.root/'Coding Work/empty'
