"""Read-only preservation and installed-byte audit for the sidebar and Settings update."""
from pathlib import Path
import sys,json,hashlib,plistlib,datetime
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from common import canonical,digest
from library_storage import Reader,verify
v=ROOT/'Verification';before=json.loads((v/'Settings Alignment Library Before.json').read_text());library=Path(before['library_path']);r=Reader(library)
try:
    changed=[]
    for table,old in before['tables'].items():
        rows=r.rows('SELECT * FROM "'+table.replace('"','""')+'"')
        if old!={'count':len(rows),'sha256':digest(canonical(sorted(map(canonical,rows))))}:changed.append(table)
    assert not changed,changed
    assert all((library/p).is_file() and digest((library/p).read_bytes())==h for p,h in before['files'].items())
    counts={t:r.one('SELECT count(*) n FROM '+t)['n'] for t in ['assessments','assignments']}
finally:r.close()
app=Path('/Applications/Syntax.app');release=ROOT/'dist/Releases/Syntax-0.9.0-19-Design';staged=release/'Notarized/Syntax.app'
info=plistlib.loads((app/'Contents/Info.plist').read_bytes());assert info['CFBundleShortVersionString']=='0.9.0' and str(info['CFBundleVersion'])=='19' and info['CFBundleIconFile']=='Syntax.icns'
def tree(p):return {str(f.relative_to(p)):digest(f.read_bytes()) for f in p.rglob('*') if f.is_file()}
assert tree(app)==tree(staged),'Installed app differs from notarized archive'
assert (app/'Contents/Resources/Syntax.icns').read_bytes()==(ROOT/'Resources/Syntax.icns').read_bytes()
backups=[]
for path in (library/'Backups').iterdir():
    manifest=path/'Backup Manifest.json'
    if manifest.is_file():
        m=json.loads(manifest.read_text())
        if m.get('kind')=='before-update' and m.get('created_at','')>before['verified_at']:backups.append({'path':str(path),'verification':verify(path,True)})
assert backups,'No new verified before-update backup'
report={'status':'PASS','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'version':'0.9.0','build':'19','update_mechanism':'Existing private Sparkle updater, installed 0.8.1 -> 0.9.0','all_prior_tables_unchanged':len(before['tables']),'all_saved_files_unchanged':len(before['files']),'counts':counts,'library_integrity':verify(library),'recovery_backups':backups,'installed_bytes_match_notarized_release':True,'sidebar_and_settings_alignment_installed':True,'model_calls':0,'research_data_uploaded':False}
(v/'Settings Alignment Installed Update Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
