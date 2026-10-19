#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONHOME="$PWD/Runtime"
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
Runtime/bin/python3.12 -s -B -m unittest discover -s Tests/EngineTests -v
