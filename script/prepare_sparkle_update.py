"""Prepare a signed Sparkle feed from a verified notarized release. Never uploads."""
import argparse, hashlib, json, plistlib, shutil, subprocess, xml.etree.ElementTree as ET
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--app', required=True, type=Path)
p.add_argument('--zip', required=True, type=Path)
p.add_argument('--notes', required=True, type=Path)
p.add_argument('--output', required=True, type=Path)
a = p.parse_args()
root = Path(__file__).resolve().parents[1]
settings = json.loads((root / 'Resources/Update Configuration.json').read_text())
app, archive, output = a.app.resolve(), a.zip.resolve(), a.output.resolve()
info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
assert info['CFBundleIdentifier'] == 'io.pathways.syntax'
assert info.get('SyntaxDistribution') is True and 'SyntaxDevelopmentRoot' not in info
assert info['SUPublicEDKey'] == settings['public_ed_key']
assert info['SUFeedURL'] == settings['feed_url']
assert info['SURequireSignedFeed'] and info['SUVerifyUpdateBeforeExtraction']
for command in [['codesign', '--verify', '--deep', '--strict', str(app)], ['xcrun', 'stapler', 'validate', str(app)], ['spctl', '--assess', '--type', 'execute', str(app)]]:
    subprocess.run(command, check=True)
verification = json.loads((archive.parent / 'Release Verification.json').read_text())
assert verification['status'] == 'PASS' and verification['zip_sha256'] == hashlib.sha256(archive.read_bytes()).hexdigest()
assert verification['app_version'] == info['CFBundleShortVersionString'] and verification['build'] == info['CFBundleVersion']
if output.exists(): raise SystemExit('Choose a fresh feed staging directory to preserve prior releases.')
output.mkdir(parents=True)
name = f"Syntax-{info['CFBundleShortVersionString']}-{info['CFBundleVersion']}"
shutil.copy2(archive, output / (name + '.zip'))
(output / (name + '.html')).write_text(a.notes.read_text())
tool = root / '.build/artifacts/sparkle/Sparkle/bin/generate_appcast'
subprocess.run([str(tool), '--account', settings['keychain_account'], '--maximum-deltas', '0', '--embed-release-notes', '--download-url-prefix', 'https://updates.eighthclimelabs.com/syntax/releases/', '-o', str(output / 'appcast.xml'), str(output)], check=True)
feed = ET.parse(output / 'appcast.xml').getroot()
enclosures = feed.findall('./channel/item/enclosure')
assert enclosures and all(e.attrib['url'].startswith('https://updates.eighthclimelabs.com/syntax/releases/Syntax-') for e in enclosures)
assert all(e.attrib.get('{http://www.andymatuschak.org/xml-namespaces/sparkle}edSignature') for e in enclosures)
# Sparkle 2.10 embeds a signature in the generated appcast itself.
verifier = root / 'script/verify_sparkle.mjs'
subprocess.run(['node', str(verifier), settings['public_ed_key'], str(output / 'appcast.xml')], check=True)
for enclosure in enclosures:
    signature = enclosure.attrib['{http://www.andymatuschak.org/xml-namespaces/sparkle}edSignature']
    filename = enclosure.attrib['url'].rsplit('/', 1)[-1]
    subprocess.run(['node', str(verifier), settings['public_ed_key'], str(output / filename), signature, enclosure.attrib['length']], check=True)
report = {'status': 'STAGED_NOT_PUBLISHED', 'version': info['CFBundleShortVersionString'], 'build': info['CFBundleVersion'], 'publish_order': ['releases/' + name + '.zip', 'appcast.xml'], 'files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.is_file()}}
(output / 'Publication.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
