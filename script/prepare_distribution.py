"""Create Syntax's signed Xcode archive; never uploads or installs it."""
import argparse, datetime, hashlib, json, plistlib, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--app',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();source=a.app.resolve();folder=a.output.resolve()
info=plistlib.loads((source/'Contents/Info.plist').read_bytes());assert info['CFBundleIdentifier']=='io.pathways.syntax' and info['SyntaxDistribution'] and 'SyntaxDevelopmentRoot' not in info
subprocess.run(['codesign','--verify','--deep','--strict',str(source)],check=True)
details=subprocess.run(['codesign','-dvvv',str(source)],capture_output=True,text=True,check=True).stderr
assert all(s in details for s in ['Authority=Developer ID Application:','TeamIdentifier=3CCKFLGVCW','Timestamp=','runtime'])
archive=folder/'Syntax.xcarchive';app=archive/'Products/Applications/Syntax.app'
if archive.exists():raise SystemExit('Archive exists; choose a fresh output folder.')
app.parent.mkdir(parents=True,exist_ok=True);subprocess.run(['ditto',str(source),str(app)],check=True)
(archive/'Info.plist').write_bytes(plistlib.dumps({'ArchiveVersion':2,'Name':'Syntax','CreationDate':datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),'ApplicationProperties':{'ApplicationPath':'Applications/Syntax.app','Architectures':['arm64'],'CFBundleIdentifier':info['CFBundleIdentifier'],'CFBundleShortVersionString':info['CFBundleShortVersionString'],'CFBundleVersion':info['CFBundleVersion'],'SigningIdentity':'Developer ID Application: Ryan Stoll (3CCKFLGVCW)','Team':'3CCKFLGVCW'}}))
zipfile=folder/f"Syntax-{info['CFBundleShortVersionString']}-{info['CFBundleVersion']}-For Notarization.zip"
subprocess.run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(app),str(zipfile)],check=True)
report={'status':'READY_FOR_NOTARIZATION','version':info['CFBundleShortVersionString'],'build':info['CFBundleVersion'],'archive':str(archive),'submission_zip':str(zipfile),'submission_sha256':hashlib.sha256(zipfile.read_bytes()).hexdigest(),'signature_details':details,'notarization':'NOT_SUBMITTED'}
(folder/'Distribution Preparation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
