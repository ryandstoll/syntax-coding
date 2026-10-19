#!/usr/bin/env python3
"""Verify private release delivery without logging activation credentials."""
import argparse, hashlib, json, pathlib, urllib.request, urllib.error, datetime
p=argparse.ArgumentParser();p.add_argument('--feed',action='store_true');p.add_argument('--version',default='0.6.0');p.add_argument('--build',default='15');p.add_argument('--stage',type=pathlib.Path);p.add_argument('--report-prefix',default='Live Update');a=p.parse_args()
root=pathlib.Path(__file__).resolve().parents[1]
stage=a.stage or root/'dist/Releases/Syntax-0.6.0-15-Final/Update Feed'
name=f'Syntax-{a.version}-{a.build}'
secret=next((root/'Private Update Access/Release Mac').glob('*.activation-code.txt')).read_text().strip()
base='https://updates.eighthclimelabs.com'
checks=[]
def request(path, expected, auth=True, headers=None, method='GET'):
    h={'User-Agent':'SyntaxReleaseVerification/0.6.0'};h.update(headers or {})
    if auth:h['Authorization']='Bearer '+secret
    req=urllib.request.Request(base+path,headers=h,method=method)
    try:r=urllib.request.urlopen(req,timeout=90)
    except urllib.error.HTTPError as e:r=e
    body=r.read();status=r.status
    assert status==expected,(path,status,expected)
    checks.append({'path':path,'method':method,'status':status,'bytes':len(body),'range':h.get('Range')})
    return body,dict(r.headers)
request('/syntax/access',204)
request('/syntax/appcast.xml',401,False)
request('/syntax/releases/'+name+'.zip',401,False)
request('/syntax/access',401,False,{'Authorization':'Bearer invalid'})
request('/syntax/appcast.xml?token=invalid',404,False)
request('/syntax/.access/anything.json',404)
request('/syntax/access',405,method='POST')
request('/verbatim/access',401)
archive=stage/(name+'.zip');expected=archive.read_bytes()
body,h=request('/syntax/releases/'+archive.name,200)
assert hashlib.sha256(body).digest()==hashlib.sha256(expected).digest()
for value,part in [('bytes=0-1023',expected[:1024]),('bytes=-1024',expected[-1024:]),('bytes=1024-2047',expected[1024:2048])]:
    b,_=request('/syntax/releases/'+archive.name,206,headers={'Range':value});assert b==part
request('/syntax/releases/'+archive.name,304,headers={'If-None-Match':h['ETag']})
request('/syntax/releases/'+archive.name,416,headers={'Range':'bytes=999999999-1000000000'})
b,head=request('/syntax/releases/'+archive.name,200,method='HEAD');assert not b and int(head['Content-Length'])==len(expected)
if a.feed:
    for name,path in [('appcast.xml','appcast.xml'),(name+'.html','release-notes/'+name+'.html')]:
        b,_=request('/syntax/'+path,200);assert b==(stage/name).read_bytes()
        (root/'Verification'/(a.report_prefix+' '+name)).write_bytes(b)
report={'status':'PASS','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'archive_sha256':hashlib.sha256(body).hexdigest(),'archive_bytes':len(body),'feed_verified':a.feed,'checks':checks,'credential_logged':False}
(root/'Verification'/(a.report_prefix+(' Feed Verification.json' if a.feed else ' Archive Verification.json'))).write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'PASS','checks':len(checks),'archive_bytes':len(body),'feed_verified':a.feed}))
