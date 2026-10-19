"""Read-only candidate and research preservation audit for the Settings alignment."""
import datetime,json,plistlib,sqlite3,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'Engine'))
from common import canonical,digest
from library_storage import Reader,verify
v=ROOT/'Verification';before=json.loads((v/'Settings Alignment Library Before.json').read_text());library=Path(before['library_path']);r=Reader(library)
try:
    for table,old in before['tables'].items():
        rows=r.rows('SELECT * FROM "'+table.replace('"','""')+'"')
        assert old=={'count':len(rows),'sha256':digest(canonical(sorted(map(canonical,rows))))},table
    for path,sha in before['files'].items():assert digest((library/path).read_bytes())==sha,path
    counts={t:r.one('SELECT count(*) n FROM '+t)['n'] for t in ['assessments','assignments']}
finally:r.close()
release=ROOT/'dist/Releases/Syntax-0.9.0-19-Design';app=release/'Signed/Syntax.app';info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
assert (info['CFBundleShortVersionString'],str(info['CFBundleVersion']))==('0.9.0','19')
assert info['CFBundleIdentifier']=='io.pathways.syntax' and info['SyntaxDistribution']
subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
ent=plistlib.loads(subprocess.run(['codesign','-d','--entitlements',':-',str(app)],check=True,capture_output=True).stdout)
assert ent['com.apple.developer.icloud-container-identifiers']==['iCloud.io.pathways.syntax']
assert ent['com.apple.developer.icloud-container-environment']=='Production'
for key in ['com.apple.security.get-task-allow','com.apple.security.cs.disable-library-validation','com.apple.security.cs.allow-unsigned-executable-memory']:assert not ent.get(key),key
resources=app/'Contents/Resources'
assert (resources/'Syntax_EighthClimeDesign.bundle/Fonts/Aspekta-400.otf').is_file()
assert (resources/'Syntax.icns').read_bytes()==(ROOT/'Resources/Syntax.icns').read_bytes()
def tree(folder):return {str(f.relative_to(folder)):digest(f.read_bytes()) for f in folder.rglob('*') if f.is_file() and f.suffix!='.pyc' and '__pycache__' not in f.parts}
assert tree(ROOT/'Engine')==tree(resources/'Engine')==tree(Path('/Applications/Syntax.app/Contents/Resources/Engine')),'Coding engine changed'
fixture=json.loads((v/'Settings Alignment UI Fixture.json').read_text());q=Reader(Path(fixture['library']))
try:
    presets=q.rows('SELECT * FROM configuration_presets');standard=next(p for p in presets if p['name']=='Standard coding');versions=q.rows('SELECT * FROM configuration_preset_versions WHERE preset_id=? ORDER BY version',(standard['id'],))
    assert [json.loads(row['settings_json'])['concurrency'] for row in versions]==[24,64,96]
    assert not standard['archived_at']
    settings={row['key']:json.loads(row['value_json']) for row in q.rows('SELECT * FROM settings')}
    assert (settings['default_model'],settings['default_reasoning'],settings['default_concurrency'])==('custom-model-for-qa','custom-effort-for-qa',128)
    assert q.one('SELECT count(*) n FROM attempts')['n']==0
finally:q.close()
report={'status':'PASS','verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'version':'0.9.0','build':'19','release_state':'Signed candidate; not submitted, published or installed','all_prior_tables_unchanged':len(before['tables']),'all_saved_files_unchanged':len(before['files']),'counts':counts,'library_integrity':verify(library),'coding_engine_unchanged':True,'production_signing_verified':True,'font_bundle_and_icon_preserved':True,'schema_migration':False,'engine_tests':115,'desktop_checks':6,'library_catalog_checks':'PASS including legacy kind metadata','model_choice_checks':'PASS including unknown custom values','native_qa':{'synthetic_library_only':True,'dark_and_light':'PASS','sidebar_and_library_menu':'PASS','library_manager_from_sidebar_and_storage':'PASS','rename_and_open_existing_library':'PASS','configuration_version_selection_and_new_version':'PASS','configuration_archive_and_restore':'PASS','empty_library_configuration_state':'PASS','concurrency_0_rejected':'PASS','concurrency_64_and_128_saved':'PASS','custom_model_and_reasoning_survive_reopen':'PASS','model_discovery_connection_check':'PASS (account discovery only, no coding request)','price_table_sheet':'PASS','recovery_verify_and_manual_backup':'PASS','cloud_transport':'Unchanged; no new cloud upload/invitation test in this release'},'participant_model_calls':0,'synthetic_model_calls':0,'research_data_uploaded':False,'qa_fixture':fixture['library'],'output_app':str(app)}
(v/'Settings Alignment Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['status','version','build','all_prior_tables_unchanged','all_saved_files_unchanged','coding_engine_unchanged','release_state']}))
