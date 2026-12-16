"""Read-only preservation and installed-byte audit for the icon-only update."""
import json
from installed_update import audit_update

if __name__ == '__main__':
    report = audit_update(baseline='Icon Update Before.json', report_name='Icon Installed Update Verification.json',
                          previous='0.8.0', version='0.8.1', build='18', variant='Icon',
                          feature='requested_icon_installed')
    print(json.dumps(report, indent=2))
