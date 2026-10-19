"""Lossless data, immutable assets, and JSON utilities for Syntax."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, os, uuid

def now(): return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def uid(): return str(uuid.uuid4())
def digest(data): return hashlib.sha256(data if isinstance(data,bytes) else data.encode('utf-8')).hexdigest()
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def strict_json(text):
    def pairs(items):
        obj={}
        for k,v in items:
            if k in obj: raise ValueError('Duplicate JSON key: '+k)
            obj[k]=v
        return obj
    return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Non-finite JSON number: '+x)))
def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    data=data.encode('utf-8') if isinstance(data,str) else data
    temp=path.with_name('.'+path.name+'.'+uid()+'.tmp')
    try:
        with temp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
        fd=os.open(path.parent,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if temp.exists():temp.unlink()
def require(test,message):
    if not test:raise ValueError(message)
def spans_text(block,sentences):
    """Join adjacent selected spans exactly; separate nonadjacent spans by LF."""
    if not sentences:return ''
    groups=[];start=sentences[0]['start_character'];end=sentences[0]['end_character']
    for s in sentences[1:]:
        if s['start_character']==end:end=s['end_character']
        else:groups.append(block[start:end]);start=s['start_character'];end=s['end_character']
    groups.append(block[start:end]);return '\n'.join(groups)
