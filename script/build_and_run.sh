#!/usr/bin/env bash
set -euo pipefail
MODE="${1:-run}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
APP_NAME="Syntax"
BUNDLE_ID="io.pathways.syntax"
export CLANG_MODULE_CACHE_PATH="$ROOT_DIR/.build/ModuleCache"
export SWIFTPM_MODULECACHE_OVERRIDE="$ROOT_DIR/.build/ModuleCache"
mkdir -p "$CLANG_MODULE_CACHE_PATH"
if pgrep -x "$APP_NAME" >/dev/null; then
  if ! PYTHONHOME="$ROOT_DIR/Runtime" "$ROOT_DIR/Runtime/bin/python3.12" -s -B - <<'CHECK'
from pathlib import Path
import sqlite3,sys
for parent in [Path('Development Library'),Path('Verification'),Path.home()/'Library/Application Support/Syntax/Libraries']:
    if not parent.exists():continue
    for path in parent.rglob('Research.sqlite'):
        try:
            conn=sqlite3.connect('file:'+str(path.resolve())+'?mode=ro',uri=True)
            active=conn.execute("SELECT id FROM runs WHERE state IN ('running','preflight','pausing','cancelling') LIMIT 1").fetchone();conn.close()
            if active:raise SystemExit(1)
        except sqlite3.Error:raise SystemExit('Could not verify an existing library is idle: '+str(path))
CHECK
  then
    echo 'Pause/drain coding and quit Syntax before rebuilding.' >&2
    exit 1
  fi
  pkill -x "$APP_NAME" || true
fi

FLAGS=(--scratch-path "$ROOT_DIR/.build" --cache-path "$ROOT_DIR/.build/cache" --config-path "$ROOT_DIR/.build/config" --security-path "$ROOT_DIR/.build/security")
swift build "${FLAGS[@]}"
BUILD_DIR="$(swift build "${FLAGS[@]}" --show-bin-path)"
STAGING="$ROOT_DIR/dist/.Syntax-staging.app"
if [ -d "$STAGING" ]; then mv "$STAGING" "$ROOT_DIR/dist/.Syntax-abandoned-$(date +%s).app"; fi
python3 script/package_app.py --binary "$BUILD_DIR/Syntax" --output "$STAGING"
if [ -d dist/Syntax.app ]; then mv dist/Syntax.app "dist/.Syntax-previous-$(date +%s).app"; fi
mv "$STAGING" dist/Syntax.app
open_app() { /usr/bin/open -n "$ROOT_DIR/dist/Syntax.app"; }
case "$MODE" in
 run) open_app ;;
 --build-only) ;;
 --verify) open_app; sleep 1; pgrep -x Syntax >/dev/null ;;
 --debug) lldb -- "$ROOT_DIR/dist/Syntax.app/Contents/MacOS/Syntax" ;;
 --logs) open_app; /usr/bin/log stream --info --style compact --predicate 'process == "Syntax"' ;;
 --telemetry) open_app; /usr/bin/log stream --info --style compact --predicate 'subsystem == "io.pathways.syntax"' ;;
 *) echo 'usage: build_and_run.sh [run|--build-only|--verify|--debug|--logs|--telemetry]' >&2; exit 2 ;;
esac
