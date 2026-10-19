"""Versioned public price catalogs and auditable API-equivalent estimates.

No model calls, credentials, or transcript data are sent by this module. Prices
are an explicit Standard/global USD comparison, never actual ChatGPT charges.
"""
from pathlib import Path
from decimal import Decimal
import json,re,urllib.request,urllib.parse
from common import now,uid,canonical,digest,atomic,require
ROOT=Path(__file__).resolve().parent
SOURCE='https://developers.openai.com/api/docs/pricing'
DOWNLOAD=SOURCE+'.md'
LIMIT=2*1024*1024
BASIS='Standard API · Global processing · USD per 1M tokens'
ASSUMPTIONS=[
 'API-equivalent estimate, not a ChatGPT charge. Standard API prices and global processing are the comparison basis; the ChatGPT service tier is not inferred.',
 'Each request is priced independently. Long-context rates apply to the whole request above 272,000 input tokens.',
 'Cached input and cache writes are subsets of total input, charged at their respective rates. Reasoning is included in output and is not charged again.',
 'All attempts with reported usage are included, including retries, failed responses, and synthetic connection checks. Unreported usage is excluded and marked partial.',
 'Requested model identifiers are used when the execution mechanism does not expose an effective identifier. Unknown identifiers are not mapped to a different model.',
 'Missing input-category counts produce a range across possible allocations. This is uncertainty in the estimate, not an additional charge.',
 'Tool charges, taxes, regional premiums and non-Standard modes are outside this comparison.'
]

def install(repo):
    # Compatible additive extension to library v2. Existing scientific records
    # are untouched; price history is included in normal database/asset backups.
    repo.db.executescript('''
    CREATE TABLE IF NOT EXISTS pricing_catalogs(id TEXT PRIMARY KEY,checked_at TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_asset_id TEXT NOT NULL REFERENCES assets(id),document_asset_id TEXT NOT NULL REFERENCES assets(id));
    CREATE TABLE IF NOT EXISTS run_pricing(run_id TEXT PRIMARY KEY REFERENCES runs(id),catalog_id TEXT REFERENCES pricing_catalogs(id),created_at TEXT NOT NULL,basis_json TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS cost_estimates(id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES run_pricing(run_id),usage_sha256 TEXT NOT NULL,document_asset_id TEXT NOT NULL REFERENCES assets(id),created_at TEXT NOT NULL,UNIQUE(run_id,usage_sha256));
    ''')
    for table in ['pricing_catalogs','run_pricing','cost_estimates']:
        for operation in ['UPDATE','DELETE']:
            repo.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'Pricing history is immutable.'); END")
    repo.db.commit()
    if not repo.one('SELECT id FROM pricing_catalogs LIMIT 1'):
        seed=json.loads((ROOT/'pricing_seed.json').read_text())
        raw=(ROOT/'pricing_source.md').read_bytes()
        require(digest(raw)==seed['source_sha256'],'Bundled pricing source failed integrity verification.')
        save_catalog(repo,raw,seed['checked_at'])

def parse(raw):
    require(len(raw)<=LIMIT,'Pricing response is too large.')
    text=raw.decode('utf-8')
    require('Short context: ≤272K input tokens. Long context: >272K input tokens.' in text,'Pricing context rules changed. The previous catalog has been retained.')
    matches=list(re.finditer(r'^### Standard pricing data\s*\n(.*?)(?=^### |\Z)',text,re.M|re.S))
    require(len(matches)==1,'The public Standard pricing table could not be identified. The previous catalog has been retained.')
    lines=[line for line in matches[0][1].splitlines() if line.startswith('|')]
    header=['Model','Short context input','Short context cached input','Short context cache writes','Short context output','Long context input','Long context cached input','Long context cache writes','Long context output']
    cells=lambda line:[v.strip() for v in line.strip('|').split('|')]
    require(lines and cells(lines[0])==header,'The public pricing format changed. The previous catalog has been retained.')
    rates=[];seen=set()
    for line in lines[2:]:
        values=cells(line);require(len(values)==9,'Malformed pricing row.')
        # Only remove the explicit context annotation published in this table.
        model=re.sub(r' \(<272K context length\)$','',values[0])
        require(re.fullmatch(r'[a-z0-9][a-z0-9.\-]*',model) and model not in seen,'Unexpected or duplicated model in pricing table.')
        seen.add(model);numbers=[]
        for v in values[1:]:
            require(v=='-' or re.fullmatch(r'\$\d+(?:\.\d+)?',v),'Unsupported public price format.')
            numbers.append(None if v=='-' else str(Decimal(v[1:])))
        require(numbers[0] is not None and numbers[3] is not None,'Missing Standard input/output price.')
        require((numbers[4] is None)==(numbers[7] is None),'Incomplete long-context pricing row.')
        rates.append({'id':model,'source_label':values[0],'short':dict(zip(['input','cached','write','output'],numbers[:4])),'long':dict(zip(['input','cached','write','output'],numbers[4:])) if numbers[4] is not None else None})
    require(len(rates)>=3,'The public pricing table is incomplete.')
    return rates

def save_catalog(repo,raw,checked_at=None):
    rates=parse(raw);stamp=checked_at or now();cid=uid()
    document={'id':cid,'checked_at':stamp,'source_url':SOURCE,'download_url':DOWNLOAD,'source_sha256':digest(raw),'currency':'USD','unit_tokens':1000000,'basis':BASIS,'long_context_above':272000,'rates':rates,'assumptions':ASSUMPTIONS,'parser_version':1}
    with repo.transaction():
        repo.insert('pricing_catalogs',id=cid,checked_at=stamp,source_sha256=digest(raw),source_asset_id=repo.asset(raw,'text/markdown'),document_asset_id=repo.asset(canonical(document),'application/json'))
    return document

class OfficialRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        require(urllib.parse.urlsplit(newurl).scheme=='https' and urllib.parse.urlsplit(newurl).netloc=='developers.openai.com','Pricing download redirected away from the official source.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download():
    request=urllib.request.Request(DOWNLOAD,headers={'User-Agent':'Syntax/0.4 public-pricing','Accept':'text/markdown'})
    with urllib.request.build_opener(OfficialRedirects()).open(request,timeout=25) as response:
        raw=response.read(LIMIT+1)
    parse(raw) # Fail closed before committing any change on the writer thread.
    return raw

def catalog(repo,cid=None):
    row=repo.one('SELECT * FROM pricing_catalogs WHERE id=?',(cid,)) if cid else repo.one('SELECT * FROM pricing_catalogs ORDER BY rowid DESC LIMIT 1')
    return json.loads(repo.read_asset(row['document_asset_id'])) if row else None

def bind(repo,run_id,retrospective=False):
    existing=repo.one('SELECT * FROM run_pricing WHERE run_id=?',(run_id,))
    if existing:return existing
    run=repo.one('SELECT * FROM runs WHERE id=?',(run_id,));require(run,'Unknown coding run.')
    require(run['execution_mode']=='model','Manual coding does not have model token costs.')
    current=catalog(repo);stamp=now()
    basis={'basis':BASIS,'retrospective':retrospective,'bound_at':stamp,'pricing_checked_at':current['checked_at'] if current else None,'requested_model':json.loads(run['configuration_snapshot_json'])['model'],'assumptions':ASSUMPTIONS}
    with repo.transaction():
        repo.insert('run_pricing',run_id=run_id,catalog_id=current['id'] if current else None,created_at=stamp,basis_json=canonical(basis))
    return repo.one('SELECT * FROM run_pricing WHERE run_id=?',(run_id,))

def raw_usage(repo,attempt):
    # Original events are content-addressed. Never trust a mutable sidecar to
    # supply unverified usage. No source language is included in estimates.
    key=tuple(attempt.get(k) for k in ['id','events_asset_id','input_tokens','cached_input_tokens','output_tokens','reasoning_tokens'])
    cache=getattr(repo,'_pricing_usage_cache',None)
    if cache is None:cache={};repo._pricing_usage_cache=cache
    if key in cache:return dict(cache[key])
    extra={};asset=attempt.get('events_asset_id')
    if asset:
        for line in repo.read_asset(asset).splitlines():
            try:event=json.loads(line)
            except (ValueError,TypeError):continue
            if isinstance(event,dict) and (event.get('type')=='turn.completed' or ('type' not in event and isinstance(event.get('usage'),dict))):extra=event.get('usage') or {}
    usage={k:attempt.get(k) for k in ['input_tokens','cached_input_tokens','output_tokens','reasoning_tokens']}
    usage['cache_write_input_tokens']=extra.get('cache_write_input_tokens')
    for k in ['input_tokens','cached_input_tokens','output_tokens']:
        if k in extra:require(extra[k]==usage[k],'Recorded usage differs from the saved request events.')
    if attempt.get('finished_at'):cache[key]=dict(usage)
    return usage

def quote(usage,rate):
    """Exact Decimal bounds; input categories partition total input, never add."""
    if rate is None:return {'low':None,'high':None,'issue':'No published price for this exact model identifier.'}
    for key in ['input_tokens','output_tokens','cached_input_tokens','cache_write_input_tokens']:
        value=usage.get(key)
        if value is not None and (type(value) is not int or value<0):return {'low':None,'high':None,'issue':'Invalid token measurement.'}
    total=usage.get('input_tokens');output=usage.get('output_tokens')
    if total is None or output is None:return {'low':None,'high':None,'issue':'Input or output usage was not reported.'}
    long=total>272000;prices=rate['long'] if long else rate['short']
    if prices is None:return {'low':None,'high':None,'issue':'No published price for this request context length.'}
    cached=usage.get('cached_input_tokens');writes=usage.get('cache_write_input_tokens')
    # A dash in the write column means there is no separate write rate.
    costs={'input':Decimal(prices['input']),'cached':Decimal(prices['cached'] or prices['input']),'write':Decimal(prices['write'] or prices['input'])}
    known=(cached or 0)+(writes or 0)
    if known>total:return {'low':None,'high':None,'issue':'Input category counts exceed total input.'}
    if cached and prices['cached'] is None:return {'low':None,'high':None,'issue':'Cached usage was reported but no cached-input price is published.'}
    fixed=Decimal(cached or 0)*costs['cached']+Decimal(writes or 0)*costs['write']+Decimal(output)*Decimal(prices['output'])
    possible=[costs['input']]
    if cached is None:possible.append(costs['cached'])
    if writes is None:possible.append(costs['write'])
    remaining=total-known;low=(fixed+remaining*min(possible))/1000000;high=(fixed+remaining*max(possible))/1000000
    return {'low':str(low),'high':str(high),'context':'long' if long else 'short','rates':prices,'issue':'Input-category breakdown is incomplete; range shown.' if low!=high else None}

def snapshot(repo,run_id):
    binding=repo.one('SELECT * FROM run_pricing WHERE run_id=?',(run_id,))
    if not binding:return None
    price=catalog(repo,binding['catalog_id']) if binding['catalog_id'] else None
    basis=json.loads(binding['basis_json']);rates={r['id']:r for r in price['rates']} if price else {};details=[]
    for a in repo.rows('SELECT * FROM attempts WHERE run_id=? ORDER BY started_at,id',(run_id,)):
        usage=raw_usage(repo,a);model=a['effective_model'] or basis['requested_model'];q=quote(usage,rates.get(model))
        details.append({'id':a['id'],'kind':a['kind'],'number':a['number'],'state':a['state'],'started_at':a['started_at'],'finished_at':a['finished_at'],'model':model,'usage':usage,'usage_events_sha256':a['events_asset_id'],'quote':q})
    signature=digest(canonical(details));prior=repo.one('SELECT * FROM cost_estimates WHERE run_id=? AND usage_sha256=?',(run_id,signature))
    if prior:return json.loads(repo.read_asset(prior['document_asset_id']))
    def group(items):
        measured=[a for a in items if a['quote']['low'] is not None]
        return {'low':str(sum((Decimal(a['quote']['low']) for a in measured),Decimal(0))) if measured else None,'high':str(sum((Decimal(a['quote']['high']) for a in measured),Decimal(0))) if measured else None,'attempt_count':len(items),'measured_attempts':len(measured),'partial':len(measured)<len(items)}
    return {'id':uid(),'run_id':run_id,'created_at':now(),'usage_sha256':signature,'pricing':price,'basis':basis,'coding':group([a for a in details if a['kind']=='participant']),'connection_checks':group([a for a in details if a['kind']=='smoke']),'overall':group(details),'attempts':details,'actual_api_charge':None}

def save_estimate(repo,run_id):
    value=snapshot(repo,run_id)
    if value is None:return None
    if not repo.one('SELECT id FROM cost_estimates WHERE id=?',(value['id'],)):
        with repo.transaction():repo.insert('cost_estimates',id=value['id'],run_id=run_id,usage_sha256=value['usage_sha256'],document_asset_id=repo.asset(canonical(value),'application/json'),created_at=value['created_at'])
    # An independently saved artifact; original coding manifests/results stay intact.
    atomic(repo.root/'Runs'/run_id/'Cost Estimates'/(value['id']+'.json'),canonical(value))
    return value

def latest(repo,run_id):
    row=repo.one('SELECT * FROM cost_estimates WHERE run_id=? ORDER BY rowid DESC LIMIT 1',(run_id,))
    return json.loads(repo.read_asset(row['document_asset_id'])) if row else None

def export_estimates(repo,run_ids):
    values=[]
    for rid in run_ids:
        for row in repo.rows('SELECT * FROM cost_estimates WHERE run_id=? ORDER BY rowid',(rid,)):
            values.append(json.loads(repo.read_asset(row['document_asset_id'])))
        run=repo.one('SELECT state FROM runs WHERE id=?',(rid,))
        if run and run['state'] in ACTIVE_STATES:
            current=display(repo,rid)
            if current is not None and not any(v['run_id']==rid and v['usage_sha256']==current['usage_sha256'] for v in values):values.append(current)
    return values

ACTIVE_STATES=('queued','preflight','running','pausing','cancelling')

def update_progress(repo,run_id):
    run=repo.one('SELECT state FROM runs WHERE id=?',(run_id,))
    if run and run['state'] in ACTIVE_STATES:
        value=snapshot(repo,run_id)
        if value is not None:
            value['provisional']=True
            atomic(repo.root/'Runs'/run_id/'Current API Estimate.json',canonical(value))
        return value
    return save_estimate(repo,run_id)

def display(repo,run_id):
    run=repo.one('SELECT state FROM runs WHERE id=?',(run_id,))
    if run and run['state'] in ACTIVE_STATES:
        value=snapshot(repo,run_id)
        if value is not None:value['provisional']=True
        return value
    return latest(repo,run_id)
