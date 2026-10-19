#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
swift test
bash script/test.sh
python3 -m unittest discover -s Tests/Repository -v
if [ ! -x .build/release-tools/bin/python ]; then echo "Run python3 script/release.py setup once to install release test tools." >&2; exit 1; fi
"${SYNTAX_RELEASE_PYTHON:-.build/release-tools/bin/python}" -m unittest discover -s Tests/Tooling -v
for check in script/test_desktop.sh script/test_research_directory.sh script/test_run_measurements.sh script/test_run_presentation.sh script/test_cost_formatting.sh script/test_model_choices.sh script/test_library_catalog.sh script/test_environment.sh script/test_update_access.sh; do bash "$check"; done
