"""Build Syntax's drag-to-Applications DMG. Never uploads or changes installed apps.
Install the pinned packaging dependency in an isolated environment:
    python3 -m venv /tmp/syntax-dmg-tools
    /tmp/syntax-dmg-tools/bin/pip install -r script/dmg-requirements.txt
The app must already be notarized unless --preview is explicitly supplied.
"""
from pathlib import Path
import argparse, hashlib, json, os, plistlib, subprocess, tempfile
p=argparse.ArgumentParser(); p.add_argument('--app',required=True,type=Path); p.add_argument('--output',required=True,type=Path); p.add_argument('--python',required=True,type=Path); p.add_argument('--signing-config',type=Path); p.add_argument('--preview',action='store_true'); a=p.parse_args()
root=Path(__file__).resolve().parents[1]; app=a.app.resolve(); output=a.output.resolve()
if output.exists(): raise SystemExit('Preserve existing DMGs; choose a fresh output filename.')
info=plistlib.loads((app/'Contents/Info.plist').read_bytes()); version=info['CFBundleShortVersionString']; build=info['CFBundleVersion']
subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
if not a.preview:
    if not a.signing_config: raise SystemExit('A signing configuration is required for a distribution DMG.')
    if info['CFBundleIdentifier']!='io.pathways.syntax': raise SystemExit('Use the production Syntax app for distribution.')
    subprocess.run(['xcrun','stapler','validate',str(app)],check=True)
output.parent.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
with tempfile.TemporaryDirectory(prefix='syntax-dmg-') as work:
    work=Path(work); background=work/'background.png'
    subprocess.run(['swift','-module-cache-path',str(work/'ModuleCache'),str(root/'script/dmg_background.swift'),str(background),version,build,str(root/'Sources/EighthClimeDesign/Fonts'),info['LSMinimumSystemVersion']],check=True,env=env)
    settings={'format':'UDZO','filesystem':'HFS+','files':[(str(app),'Syntax.app')],'symlinks':{'Applications':'/Applications'},'hide_extensions':[],'background':str(background),'window_rect':((120,120),(680,440)),'icon_locations':{'Syntax.app':(180,220),'Applications':(500,220)},'icon_size':128,'grid_spacing':90,'text_size':13,'show_status_bar':False,'show_toolbar':False,'show_pathbar':False,'show_sidebar':False,'default_view':'icon-view','arrange_by':None}
    settings_file=work/'settings.py'; settings_file.write_text('\n'.join(f'{k} = {v!r}' for k,v in settings.items())+'\n')
    subprocess.run([str(a.python),'-m','dmgbuild','-s',str(settings_file),f'Syntax {version}',str(output)],check=True,env=env)
if a.signing_config:
    config=json.loads(a.signing_config.read_text()); subprocess.run(['codesign','--force','--sign',config['signing_identity'],'--timestamp',str(output)],check=True)
    subprocess.run(['codesign','--verify','--strict',str(output)],check=True)
subprocess.run(['hdiutil','verify',str(output)],check=True)
# Validate the copy inside the image: Finder metadata can invalidate a signed app
# even when its ordinary file bytes are unchanged.
with tempfile.TemporaryDirectory(prefix='syntax-dmg-verify-') as check_dir:
    mount=Path(check_dir)/'Mounted'
    subprocess.run(['hdiutil','attach',str(output),'-readonly','-nobrowse','-noautoopen','-mountpoint',str(mount)],check=True)
    try:
        image_app=mount/'Syntax.app'
        def hashes(folder):
            return {str(f.relative_to(folder)):hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.rglob('*') if f.is_file()}
        if hashes(image_app)!=hashes(app): raise SystemExit('The app inside the installer differs from the verified app.')
        if not (mount/'Applications').is_symlink() or str((mount/'Applications').readlink())!='/Applications':
            raise SystemExit('The installer Applications shortcut is invalid.')
        subprocess.run(['codesign','--verify','--deep','--strict',str(image_app)],check=True)
        if not a.preview:
            subprocess.run(['xcrun','stapler','validate',str(image_app)],check=True)
            subprocess.run(['spctl','--assess','--type','execute','--verbose=2',str(image_app)],check=True)
    finally:
        subprocess.run(['hdiutil','detach',str(mount)],check=True)
report={'status':'PREVIEW_NOT_FOR_DISTRIBUTION' if a.preview else 'SIGNED_DMG_WITH_NOTARIZED_APP','version':version,'build':build,'dmg':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'bytes':output.stat().st_size,'outer_dmg_notarized':False,'app_notarized':not a.preview,'installer_contents_verified':True,'architecture':'Apple Silicon','minimum_macos':info['LSMinimumSystemVersion']}
output.with_suffix('.verification.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
