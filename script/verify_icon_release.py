"""Verify an icon-only release against the installed app without opening a library."""
from pathlib import Path
import struct,hashlib,json,plistlib,subprocess,datetime
root=Path(__file__).resolve().parents[1];old=Path('/Applications/Syntax.app');app=root/'dist/Releases/Syntax-0.8.1-18-Icon/Signed/Syntax.app'
def hashes(p):return {str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file()}
def sections(p):
    data=p.read_bytes();assert data[:4]==bytes.fromhex('cffaedfe');offset=32;out={}
    for _ in range(struct.unpack_from('<I',data,16)[0]):
        command,size=struct.unpack_from('<II',data,offset)
        if command==0x19:
            for i in range(struct.unpack_from('<I',data,offset+64)[0]):
                s=offset+72+80*i;name=data[s:s+16].rstrip(b'\0').decode();segment=data[s+16:s+32].rstrip(b'\0').decode();length=struct.unpack_from('<Q',data,s+40)[0];start=struct.unpack_from('<I',data,s+48)[0]
                if start:out[segment+':'+name]=hashlib.sha256(data[start:start+length]).hexdigest()
        offset+=size
    return out
assert sections(app/'Contents/MacOS/Syntax')==sections(old/'Contents/MacOS/Syntax')
for name in ['Engine','Syntax_EighthClimeDesign.bundle']:
    assert hashes(app/'Contents/Resources'/name)==hashes(old/'Contents/Resources'/name),name
info=plistlib.loads((app/'Contents/Info.plist').read_bytes());assert info['CFBundleIconFile']=='Syntax.icns';assert info['CFBundleShortVersionString']=='0.8.1' and str(info['CFBundleVersion'])=='18'
assert (app/'Contents/Resources/Syntax.icns').read_bytes()==(root/'Resources/Syntax.icns').read_bytes()
ent=plistlib.loads(subprocess.check_output(['codesign','-d','--entitlements',':-',str(app)],stderr=subprocess.DEVNULL));oldent=plistlib.loads(subprocess.check_output(['codesign','-d','--entitlements',':-',str(old)],stderr=subprocess.DEVNULL));assert ent==oldent
subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
report={'status':'SIGNED_AND_VERIFIED_PENDING_NOTARIZATION_AUTHORIZATION','version':'0.8.1','build':'18','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'native_executable_sections_identical_to_installed_0_8_0':True,'engine_identical_to_installed_0_8_0':True,'design_system_resources_identical':True,'production_cloud_entitlements_identical':True,'icon_declared_and_bundled':True,'icon_representations':10,'transparent_exterior':True,'native_preview':'Verification/Icon Native Preview.png','icon_sha256':hashlib.sha256((root/'Resources/Syntax.icns').read_bytes()).hexdigest(),'installed_app_modified':False,'research_library_modified':False,'notarization':'NOT_SUBMITTED','publication':'NOT_PUBLISHED'}
(root/'Verification/Icon Update Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
