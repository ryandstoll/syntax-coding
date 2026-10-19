"""Issue a per-Mac Syntax update code locally. Upload only the hashed record."""
import argparse, datetime, hashlib, json, os, secrets, uuid
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--output',required=True,type=Path);p.add_argument('--expires');a=p.parse_args()
identifier=uuid.uuid4().hex;token='snt_'+identifier+'_'+secrets.token_urlsafe(32)
a.output.mkdir(parents=True,exist_ok=True,mode=0o700)
code=a.output/(identifier+'.activation-code.txt')
fd=os.open(code,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as file:file.write(token+'\n')
record={'enabled':True,'sha256':hashlib.sha256(token.encode()).hexdigest(),'name':a.name,'issued':datetime.datetime.now(datetime.timezone.utc).isoformat()}
if a.expires:record['expires']=a.expires
(a.output/(identifier+'.record.json')).write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps({'object_key':'.access/'+identifier+'.json','record':record,'activation_code_file':str(code)}))
