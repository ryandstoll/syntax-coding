"""Replace only a verified development bundle, after successful packaging."""
import argparse,plistlib,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
source=a.source.resolve();dest=a.output.absolute()
root=Path(__file__).resolve().parents[1]
if dest.is_symlink():raise SystemExit('Development output cannot be a symlink.')
for forbidden in [Path('/Applications'),Path.home()/'Library/Application Support/Syntax',root/'dist/Releases']:
    f=forbidden.resolve();d=dest.resolve()
    if d==f or d.is_relative_to(f) or f.is_relative_to(d):raise SystemExit('Choose a separate development output.')
def check(path):
    info=plistlib.loads((path/'Contents/Info.plist').read_bytes())
    if info.get('CFBundleIdentifier')!='io.pathways.syntax.development':raise SystemExit('Only development bundles can be replaced.')
check(source)
if dest.exists():check(dest);shutil.rmtree(dest)
dest.parent.mkdir(parents=True,exist_ok=True);source.rename(dest)
