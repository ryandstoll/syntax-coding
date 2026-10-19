"""Device identities and explicit run ownership. Credentials never enter replication."""
import json, os, socket
from common import atomic,canonical,uid,require

def identity(repo):
    path=repo.root/'Device Identity.json'
    # Native identity survives library moves and stays in device preferences.
    device=os.environ.get('SYNTAX_DEVICE_ID')
    name=os.environ.get('SYNTAX_DEVICE_NAME') or socket.gethostname()
    if not device:
        if path.exists():device=json.loads(path.read_text())['id']
        else:device=uid();atomic(path,canonical({'id':device}))
    return {'id':device,'name':name}

def own(repo,run_id):
    value=repo.one('SELECT * FROM run_ownership WHERE run_id=?',(run_id,))
    return value and value['device_id']==repo.device['id']

def require_owner(repo,run_id):
    value=repo.one('SELECT * FROM run_ownership WHERE run_id=?',(run_id,))
    require(value and own(repo,run_id),'This run executes on '+(value['device_name'] if value else 'its originating Mac')+'. Open Syntax there to control it.')

def describe(repo,run):
    owner=repo.one('SELECT * FROM run_ownership WHERE run_id=?',(run['id'],)) or {}
    return run|{'owner_device_name':owner.get('device_name','Unknown Mac'),'owner_device_id':owner.get('device_id'),'is_local':own(repo,run['id'])}
