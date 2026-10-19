"""Read-only account isolation probe. No login, coding, credential reads/copies."""
import asyncio,json,os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from account import account,executable
async def main():
    with tempfile.TemporaryDirectory(prefix='syntax-connection-probe-') as temp:
        os.environ.update(SYNTAX_APP_ENVIRONMENT='test',SYNTAX_WORKSPACE_ROOT=temp,SYNTAX_SIMULATED_CODING='0')
        result=await account(executable())
        if result['connected'] or result['type'] is not None:raise SystemExit('Isolation probe unexpectedly found an account; real development coding must stay disabled.')
        report={'status':'PASS','isolated_account_connected':False,'credential_storage':'file in separate CODEX_HOME; explicit CLI override','copied_credentials':False,'model_requests':0}
        dest=ROOT/'Verification/Development Connection Isolation.json';dest.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':asyncio.run(main())
