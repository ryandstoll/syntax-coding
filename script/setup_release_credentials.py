#!/usr/bin/env python3
"""Interactive local setup. Values go from hidden terminal prompts to Keychain."""
import getpass,json,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    if not sys.stdin.isatty():raise SystemExit('Run this helper in Terminal so credential entry stays local and hidden.')
    print('Syntax release uploader — local Keychain setup')
    print('Cloudflare: create Object Read & Write access for ecl-syntax-updates only.')
    print('Copy the Access Key ID and Secret Access Key from the success page.')
    print('Both entries below are hidden. Do not paste the Cloudflare API token value.')
    access=getpass.getpass('Access Key ID (hidden): ').strip()
    secret=getpass.getpass('Secret Access Key (hidden): ').strip()
    if not re.fullmatch('[a-fA-F0-9]{32}',access) or not re.fullmatch('[a-fA-F0-9]{64}',secret):raise SystemExit('Unexpected S3 credential format; nothing saved.')
    helper=ROOT/'.build/release-tools/StoreReleaseCredential'
    if not helper.is_file():raise SystemExit('Build the local Keychain helper before running this setup.')
    result=subprocess.run([str(helper)],input=json.dumps({'access_key_id':access,'secret_access_key':secret}).encode(),capture_output=True)
    print(result.stdout.decode(errors='replace'),end='')
    if result.returncode:
        print(result.stderr.decode(errors='replace'),file=sys.stderr,end='');raise SystemExit(1)
    print('Setup saved. Return to the Syntax chat and say: Credential saved.')
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:raise SystemExit('\nCancelled; no partial credential was saved.')
