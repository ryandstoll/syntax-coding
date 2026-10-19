"""Official Codex account/model RPC. No reading/copying of credential files."""
import asyncio,json,os,shutil
from pathlib import Path
from common import require

def executable(explicit=None):
    candidates=[explicit,shutil.which('codex'),'/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex']
    result=next((x for x in candidates if x and Path(x).is_file() and os.access(x,os.X_OK)),None)
    require(result,'Install the official Codex CLI or choose its executable in Settings.');return str(Path(result).resolve())
def environment():
    env={k:v for k,v in os.environ.items() if k not in ['OPENAI_API_KEY','CODEX_API_KEY','CODEX_ACCESS_TOKEN','OPENAI_BASE_URL','OPENAI_ORG_ID','OPENAI_PROJECT_ID','PYTHONHOME','PYTHONPATH','SYNTAX_CODER_CONTEXT_ROOT']}
    if os.environ.get("SYNTAX_APP_ENVIRONMENT") in ["development","test"]:
        for key in list(env):
            if key.startswith(("CODEX_","OPENAI_")) and key != "CODEX_HOME":env.pop(key,None)
        home=Path(os.environ["SYNTAX_WORKSPACE_ROOT"])/"Codex"
        require(not home.is_symlink() and home.resolve().is_relative_to(Path(os.environ["SYNTAX_WORKSPACE_ROOT"]).resolve()),"Development credentials cannot use an external linked folder.")
        home.mkdir(parents=True,exist_ok=True,mode=0o700);env["CODEX_HOME"]=str(home)
    for key in list(env):
        if key.startswith("SYNTAX_"):env.pop(key,None)
    return env
def isolation_args():
    return ['-c','cli_auth_credentials_store="file"'] if os.environ.get("SYNTAX_APP_ENVIRONMENT") in ["development","test"] else []

async def account(cli,command='status',on_login=None):
    proc=await asyncio.create_subprocess_exec(cli,*isolation_args(),'app-server','--listen','stdio://',stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,env=environment())
    diagnostics=asyncio.create_task(proc.stderr.read());counter=0
    async def call(method,params=None):
        nonlocal counter
        counter+=1;payload={'id':counter,'method':method}
        if params is not None:payload['params']=params
        proc.stdin.write((json.dumps(payload)+'\n').encode());await proc.stdin.drain()
        while True:
            line=await asyncio.wait_for(proc.stdout.readline(),45)
            require(line,'The Codex account connection closed.');r=json.loads(line)
            if r.get('id')==counter:
                if 'error' in r:raise ValueError(r['error'].get('message','Account request failed.'))
                return r.get('result',{})
    try:
        await call('initialize',{'clientInfo':{'name':'syntax','title':'Syntax','version':'0.1.0'}})
        proc.stdin.write(b'{"method":"initialized"}\n');await proc.stdin.drain()
        if command=='login':
            response=await call('account/login/start',{'type':'chatgpt'})
            if on_login:on_login(response['authUrl'])
            while True:
                line=await asyncio.wait_for(proc.stdout.readline(),600);require(line,'Sign-in ended before completion.');r=json.loads(line)
                if r.get('method')=='account/login/completed':require(r['params'].get('success'),r['params'].get('error') or 'Sign-in failed.');break
        info=await call('account/read',{'refreshToken':False});a=info.get('account') or {}
        models=[]
        if a:
            cursor=None
            while True:
                params={'limit':100}
                if cursor:params['cursor']=cursor
                result=await call('model/list',params)
                models.extend({'id':x.get('model',x['id']),'name':x.get('displayName',x['id']),'reasoning':[e.get('reasoningEffort',e) if isinstance(e,dict) else e for e in x.get('supportedReasoningEfforts',[])]} for x in result.get('data',[]))
                cursor=result.get('nextCursor')
                if not cursor:break
        return {'connected':a.get('type')=='chatgpt','type':a.get('type'),'plan':a.get('planType'),'models':models}
    finally:
        if proc.returncode is None:
            proc.terminate()
            try:await asyncio.wait_for(proc.wait(),3)
            except asyncio.TimeoutError:proc.kill();await proc.wait()
        await diagnostics
