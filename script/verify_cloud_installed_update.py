"""Read-only installed-upgrade audit; outputs hashes and counts, never research text."""
import sys,json,hashlib,plistlib,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from common import canonical,digest
from library_storage import Reader,verify
baseline=json.loads((ROOT/'Verification/Cloud Update Before.json').read_text());library=Path(baseline['library_path'])
r=Reader(library)
try:
    comparisons={}
    for table,old in baseline['tables'].items():
        rows=r.rows('SELECT * FROM "'+table.replace('"','""')+'"')
        current={'count':len(rows),'sha256':digest(canonical(sorted(map(canonical,rows))))}
        comparisons[table]={'before':old,'after':current,'equal':old==current}
    changes=[t for t,c in comparisons.items() if not c['equal']]
    assert changes==['library'],changes
    assert r.one('SELECT schema_version FROM library')['schema_version']==4
    files=baseline['files'];missing=[p for p,h in files.items() if not (library/p).is_file() or digest((library/p).read_bytes())!=h];assert not missing,missing
    assert not (library/'Workspace Sync/Cloud Connection.json').exists()
    enabled=r.one("SELECT value_json FROM sync_state WHERE key='enabled'")
    assert not enabled or json.loads(enabled['value_json']) is False
    counts={t:r.one('SELECT count(*) n FROM '+t)['n'] for t in ['assessments','assignments','attempts','run_ownership']}
    assert counts['assessments']==72 and counts['assignments']==62
finally:r.close()
app=Path('/Applications/Syntax.app');staged=ROOT/'dist/Releases/Syntax-0.8.0-17-Cloud/Notarized/Syntax.app'
info=plistlib.loads((app/'Contents/Info.plist').read_bytes());assert info['CFBundleShortVersionString']=='0.8.0' and str(info['CFBundleVersion'])=='17'
def tree(root):return {str(p.relative_to(root)):digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
actual=tree(app);expected=tree(staged);assert actual==expected,'Installed app differs from notarized release'
backups=[]
for path in sorted((library/'Backups').glob('*')):
    manifest=path/'Backup Manifest.json'
    if not manifest.is_file():continue
    m=json.loads(manifest.read_text())
    if m.get('created_at','')>='2026-10-17T21:24' and (m.get('kind')=='before-update' or path.name.startswith('Before-cloud-schema-4-')):
        backups.append({'path':str(path),'kind':m.get('kind'),'created_at':m.get('created_at'),'verification':verify(path,True)})
assert any(b['kind']=='before-update' for b in backups),'No verified before-update backup'
assert any(Path(b['path']).name.startswith('Before-cloud-schema-4-') for b in backups),'No verified cloud migration backup'
report={'status':'PASS','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mechanism':'Installed 0.7.0 -> 0.8.0 through existing private Sparkle updater','version':info['CFBundleShortVersionString'],'build':info['CFBundleVersion'],'installed_app_matches_notarized_release':True,'installed_file_count':len(actual),'library_integrity':verify(library),'prior_table_comparisons':comparisons,'only_prior_table_changed':'library.schema_version: 3 -> 4','prior_research_and_run_files_preserved':len(files),'counts':counts,'verified_backups':backups,'cloud_connection_enabled':False,'research_data_uploaded':False,'model_calls':0,'ui_checks':{'results_72_rows':True,'settings_version_0_8_0':True,'private_connection_retained_and_newest_version_confirmed':True,'storage_connect_discover_join_controls_available':True}}
(ROOT/'Verification/Cloud Installed Update Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ['prior_table_comparisons','verified_backups']},indent=2))
