#!/bin/zsh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 script/setup_release_credentials.py
read -r "reply?Press Return to close this setup window. "
