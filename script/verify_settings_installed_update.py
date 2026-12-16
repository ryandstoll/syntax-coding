"""Read-only preservation and installed-byte audit for the sidebar and Settings update."""
import json
from installed_update import audit_update

if __name__ == '__main__':
    report = audit_update(baseline='Settings Alignment Library Before.json',
                          report_name='Settings Alignment Installed Update Verification.json',
                          previous='0.8.1', version='0.9.0', build='19', variant='Design',
                          feature='sidebar_and_settings_alignment_installed')
    print(json.dumps(report, indent=2))
