"""Package Syntax with its pinned runtime and Sparkle. Never installs or uploads."""
import argparse, hashlib, json, plistlib, shutil, subprocess, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MAGIC={bytes.fromhex(h) for h in ['cffaedfe','cefaedfe','cafebabe','bebafeca','cafebabf','bfbafeca']}
def run(args):return subprocess.run([str(x) for x in args],check=True,capture_output=True,text=True)
def macho(p):
    if p.is_file() and not p.is_symlink():
        with p.open('rb') as f:return f.read(4) in MAGIC
    return False

def package(binary,destination,identity=None,version=None,build=None,cloud_config=None,environment='development'):
    from release_support import version as release_version
    release=release_version(ROOT)
    if version is not None and version!=release['version']:raise ValueError('Release.json is the version authority.')
    if build is not None and str(build)!=str(release['build']):raise ValueError('Release.json is the build authority.')
    version=release['version'];build=release['build']
    if environment=='development' and (identity or cloud_config):raise ValueError('Development packaging cannot consume production signing or cloud configuration.')
    if environment=='production' and not (identity and cloud_config):raise ValueError('Production packaging requires explicit signing and Production cloud configuration.')
    executable='Syntax' if environment=='production' else 'SyntaxDevelopment'
    if environment=='production' and json.loads(Path(cloud_config).read_text())['environment']!='Production':raise ValueError('Production packaging requires the Production CloudKit environment.')
    candidate=Path(destination).resolve()
    for forbidden in [Path('/Applications/Syntax.app'),Path.home()/'Library/Application Support/Syntax']:
        f=forbidden.resolve()
        if candidate==f or candidate.is_relative_to(f) or f.is_relative_to(candidate):raise ValueError('Packaging cannot replace installed Syntax or production data.')
    if environment=='development' and (ROOT/'dist/Releases').resolve() in [candidate,*candidate.parents]:raise ValueError('Development output cannot target release archives.')
    cloud=None
    if cloud_config:
        cloud=json.loads(Path(cloud_config).read_text())
        if not identity:raise ValueError('CloudKit requires a real Apple signing identity.')
        if cloud['container']!='iCloud.io.pathways.syntax' or cloud['team_id']!='3CCKFLGVCW':raise ValueError('Use Syntax’s separate cloud container and developer team.')
        profile=Path(cloud['profile']).expanduser();profile=(profile if profile.is_absolute() else ROOT/profile).resolve()
        raw=run(['/usr/bin/security','cms','-D','-i',profile]).stdout;value=plistlib.loads(raw.encode());ent=value['Entitlements']
        from datetime import datetime,timezone
        if value['ExpirationDate'].replace(tzinfo=timezone.utc)<=datetime.now(timezone.utc):raise ValueError('Cloud provisioning profile expired.')
        app_id=ent.get('com.apple.application-identifier') or ent.get('application-identifier')
        if app_id!='3CCKFLGVCW.io.pathways.syntax' or cloud['container'] not in ent.get('com.apple.developer.icloud-container-identifiers',[]):raise ValueError('The profile does not authorize Syntax and its container.')
        environments=ent.get('com.apple.developer.icloud-container-environment',[])
        if cloud['environment'] not in ([environments] if isinstance(environments,str) else environments):raise ValueError('The profile does not authorize this CloudKit environment.')
        services=ent.get('com.apple.developer.icloud-services',[])
        if services!='*' and 'CloudKit' not in services:raise ValueError('The profile does not authorize CloudKit.')
        cert=run(['/usr/bin/security','find-certificate','-c',identity,'-p']).stdout if len(identity)!=40 else None
        if cert:
            import ssl
            selected=hashlib.sha1(ssl.PEM_cert_to_DER_cert(cert)).hexdigest().upper()
        else:selected=identity.upper()
        if selected not in {hashlib.sha1(bytes(c)).hexdigest().upper() for c in value['DeveloperCertificates']}:raise ValueError('The profile does not include the selected signing certificate.')
    if not (ROOT/'Resources/Syntax.icns').is_file():raise ValueError('Generate the app icon with script/make_app_icon.swift and iconutil before packaging.')
    destination=Path(destination).resolve()
    if destination.exists():raise ValueError('Preserve existing app bundles; choose a fresh destination.')
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage=destination.with_name('.Syntax-'+uuid.uuid4().hex+'.app');c=stage/'Contents'
    (c/'MacOS').mkdir(parents=True);(c/'Resources').mkdir();(c/'Frameworks').mkdir()
    shutil.copy2(binary,c/'MacOS'/executable)
    for name in ['Engine','Runtime']:shutil.copytree(ROOT/name,c/'Resources'/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
    bundles=list(Path(binary).parent.glob('*.bundle'))
    if Path(binary).parent.name=='MacOS':bundles+=list((Path(binary).parent.parent/'Resources').glob('*.bundle'))
    for b in {b.name:b for b in bundles}.values():shutil.copytree(b,c/'Resources'/b.name)
    for p in (ROOT/'Resources').iterdir():
        if p.suffix in ['.txt','.json','.icns']:shutil.copy2(p,c/'Resources'/p.name)
    frameworks=list((ROOT/'.build/artifacts').glob('**/macos-arm64_x86_64/Sparkle.framework'))
    if len(frameworks)!=1:raise ValueError('Resolve the pinned Sparkle package first.')
    run(['/usr/bin/ditto',frameworks[0],c/'Frameworks/Sparkle.framework'])
    loads=run(['/usr/bin/otool','-l',c/'MacOS'/executable]).stdout
    if '@executable_path/../Frameworks' not in loads:run(['/usr/bin/install_name_tool','-add_rpath','@executable_path/../Frameworks',c/'MacOS'/executable])
    updates=json.loads((ROOT/'Resources/Update Configuration.json').read_text())
    info={'CFBundleIconFile':'Syntax.icns','CFBundleExecutable':executable,'CFBundleIdentifier':'io.pathways.syntax' if environment=='production' else 'io.pathways.syntax.development','CFBundleName':'Syntax' if environment=='production' else 'Syntax Development','CFBundleDisplayName':'Syntax' if environment=='production' else 'Syntax Development','CFBundlePackageType':'APPL','CFBundleShortVersionString':version,'CFBundleVersion':str(build),'LSMinimumSystemVersion':'14.0','NSPrincipalClass':'NSApplication','NSHighResolutionCapable':True,'NSHumanReadableCopyright':'Eighth Clime Labs','SyntaxDistribution':bool(identity),'SyntaxTranscriptHandoffVersions':[1],
        'CFBundleDocumentTypes':[{'CFBundleTypeName':'Transcript handoff','CFBundleTypeRole':'Viewer','LSHandlerRank':'Alternate','LSItemContentTypes':['public.json']}],
        'SUFeedURL':updates['feed_url'],'SUPublicEDKey':updates['public_ed_key'],'SUEnableAutomaticChecks':False,'SUAutomaticallyUpdate':False,'SUAllowsAutomaticUpdates':False,'SUEnableSystemProfiling':False,'SUScheduledCheckInterval':86400,'SURequireSignedFeed':True,'SUVerifyUpdateBeforeExtraction':True}
    info['SyntaxEnvironment']=environment
    if environment=='development':
        for key in ['CFBundleDocumentTypes','SUFeedURL','SUPublicEDKey']:info.pop(key,None)
    if cloud:
        info['SyntaxCloudKitContainer']=cloud['container'];info['SyntaxCloudKitEnvironment']=cloud['environment'];info['CKSharingSupported']=True
        shutil.copy2(profile,c/'embedded.provisionprofile')
    (c/'Info.plist').write_bytes(plistlib.dumps(info))
    notices=c/'Resources/Third Party Licenses';notices.mkdir()
    license_file=next((ROOT/'.build/checkouts/Sparkle').glob('LICENSE*'),None)
    if license_file:shutil.copy2(license_file,notices/'Sparkle.txt')
    # Python extensions and their linked libraries share the application's team.
    # No disable-library-validation, unsigned-memory or debug entitlements.
    if identity:
        for p in sorted(c.rglob('*'),key=lambda p:len(p.parts),reverse=True):
            if macho(p):run(['/usr/bin/codesign','--force','--sign',identity,'--options','runtime','--timestamp','--preserve-metadata=entitlements',p])
        for p in sorted((c/'Frameworks').rglob('*'),key=lambda p:len(p.parts),reverse=True):
            if p.is_dir() and not p.is_symlink() and p.suffix in ['.xpc','.app','.framework']:
                run(['/usr/bin/codesign','--force','--sign',identity,'--options','runtime','--timestamp','--preserve-metadata=entitlements',p])
        extra=[]
        if cloud:
            entitlements={'com.apple.developer.team-identifier':cloud['team_id'],'com.apple.application-identifier':cloud['team_id']+'.io.pathways.syntax','com.apple.developer.icloud-container-identifiers':[cloud['container']],'com.apple.developer.icloud-services':['CloudKit'],'com.apple.developer.icloud-container-environment':cloud['environment']}
            entitlement_file=destination.parent/('Syntax-'+uuid.uuid4().hex+'.entitlements')
            entitlement_file.write_bytes(plistlib.dumps(entitlements));extra=['--entitlements',entitlement_file]
        run(['/usr/bin/codesign','--force','--sign',identity,'--options','runtime','--timestamp',*extra,stage])
        if cloud:entitlement_file.unlink()
    else:run(['/usr/bin/codesign','--force','--deep','--sign','-',stage])
    run(['/usr/bin/codesign','--verify','--deep','--strict',stage])
    for p in stage.rglob('*'):
        if p.is_symlink() and not p.resolve().is_relative_to(stage):raise ValueError('External bundle link: '+str(p))
        if p.name in ['Research.sqlite','auth.json','Storage State.json','Library.json','Coding Inputs.jsonl','Staging','node_modules'] or p.suffix=='.syntaxlibrary':raise ValueError('Private/runtime state in app: '+str(p))
    if identity:
        signed=run(['/usr/bin/codesign','-d','--entitlements',':-',stage]).stdout
        entitlements=plistlib.loads(signed.encode()) if signed.strip() else {}
        for key in ['com.apple.security.get-task-allow','com.apple.security.cs.disable-library-validation','com.apple.security.cs.allow-unsigned-executable-memory']:
            if entitlements.get(key):raise ValueError('Unexpected security exception: '+key)
    if cloud:
        actual=plistlib.loads(run(['/usr/bin/codesign','-d','--entitlements',':-',stage]).stdout.encode())
        for k,v in entitlements.items():
            if actual.get(k)!=v:raise ValueError('Signed CloudKit entitlement mismatch: '+k)
    stage.rename(destination)
    report={'app':str(destination),'version':version,'build':str(build),'distribution':bool(identity),'signature':run(['/usr/bin/codesign','-dvvv',destination]).stderr,'embedded_sparkle':'2.10.0','macho_count':sum(macho(p) for p in destination.rglob('*')),'private_research_in_bundle':False}
    destination.with_suffix('.packaging.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ['app','version','build','distribution','macho_count']}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--binary',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--identity');p.add_argument('--version');p.add_argument('--build');p.add_argument('--environment',choices=['development','production'],default='development');p.add_argument('--cloud-config',type=Path);a=p.parse_args();package(a.binary,a.output,a.identity,a.version,a.build,a.cloud_config,a.environment)
