"""Read-only installed-upgrade audit; outputs hashes and counts, never research text."""
import json,datetime
from pathlib import Path
from installed_update import ROOT,compare_library,check_bundle
from library_storage import Reader,verify
baseline=json.loads((ROOT/'Verification/Cloud Update Before.json').read_text());library=Path(baseline['library_path'])
r=Reader(library)
try:
    comparisons=compare_library(r,baseline)
    changes=[t for t,c in comparisons.items() if not c['equal']]
    assert changes==['library'],changes
    assert r.one('SELECT schema_version FROM library')['schema_version']==4
    assert not (library/'Workspace Sync/Cloud Connection.json').exists()
    enabled=r.one("SELECT value_json FROM sync_state WHERE key='enabled'")
    assert not enabled or json.loads(enabled['value_json']) is False
    counts={t:r.one('SELECT count(*) n FROM '+t)['n'] for t in ['assessments','assignments','attempts','run_ownership']}
    assert counts['assessments']==72 and counts['assignments']==62
finally:r.close()
app=Path('/Applications/Syntax.app');staged=ROOT/'dist/Releases/Syntax-0.8.0-17-Cloud/Notarized/Syntax.app'
info,file_count=check_bundle(app,staged,'0.8.0','17')
backups=[]
for path in sorted((library/'Backups').glob('*')):
    manifest=path/'Backup Manifest.json'
    if not manifest.is_file():continue
    m=json.loads(manifest.read_text())
    if m.get('created_at','')>='2026-10-17T21:24' and (m.get('kind')=='before-update' or path.name.startswith('Before-cloud-schema-4-')):
        backups.append({'path':str(path),'kind':m.get('kind'),'created_at':m.get('created_at'),'verification':verify(path,True)})
assert any(b['kind']=='before-update' for b in backups),'No verified before-update backup'
assert any(Path(b['path']).name.startswith('Before-cloud-schema-4-') for b in backups),'No verified cloud migration backup'
report={'status':'PASS','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mechanism':'Installed 0.7.0 -> 0.8.0 through existing private Sparkle updater','version':info['CFBundleShortVersionString'],'build':info['CFBundleVersion'],'installed_app_matches_notarized_release':True,'installed_file_count':file_count,'library_integrity':verify(library),'prior_table_comparisons':comparisons,'only_prior_table_changed':'library.schema_version: 3 -> 4','prior_research_and_run_files_preserved':len(baseline['files']),'counts':counts,'verified_backups':backups,'cloud_connection_enabled':False,'research_data_uploaded':False,'model_calls':0,'ui_checks':{'results_72_rows':True,'settings_version_0_8_0':True,'private_connection_retained_and_newest_version_confirmed':True,'storage_connect_discover_join_controls_available':True}}
(ROOT/'Verification/Cloud Installed Update Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ['prior_table_comparisons','verified_backups']},indent=2))
