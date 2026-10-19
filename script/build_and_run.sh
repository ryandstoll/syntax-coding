#!/usr/bin/env bash
set -euo pipefail
MODE="${1:-run}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
case "$MODE" in run|--build-only|--verify|--debug|--logs|--telemetry|--reset-data) ;; *) echo 'Unknown development action.' >&2; exit 2 ;; esac
if pgrep -x SyntaxDevelopment >/dev/null; then
  echo 'Quit Syntax Development normally before rebuilding or resetting. Installed Syntax can stay open.' >&2; exit 1
else
  STATUS=$?; if [ "$STATUS" -ne 1 ]; then echo 'Could not check development process status.' >&2; exit 2; fi
fi
if [ "$MODE" = '--reset-data' ]; then python3 script/reset_development.py; exit; fi
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
export CLANG_MODULE_CACHE_PATH="$ROOT_DIR/.build/ModuleCache"
FLAGS=(--scratch-path "$ROOT_DIR/.build" --cache-path "$ROOT_DIR/.build/cache" --config-path "$ROOT_DIR/.build/config" --security-path "$ROOT_DIR/.build/security")
swift build "${FLAGS[@]}"
BUILD_DIR="$(swift build "${FLAGS[@]}" --show-bin-path)"
APP_OUTPUT="${SYNTAX_APP_OUTPUT:-$ROOT_DIR/dist/Syntax Development.app}"
# The packager always requires a fresh target. Keep previous dev output until the new package succeeds.
STAGING="$ROOT_DIR/dist/.Syntax-development-$(uuidgen).app"
python3 script/package_app.py --environment development --binary "$BUILD_DIR/Syntax" --output "$STAGING"
python3 script/install_development.py --source "$STAGING" --output "$APP_OUTPUT"
ARGS=(); if [ "${SYNTAX_REAL_CODING:-0}" = 1 ]; then ARGS=(--real-coding); fi
case "$MODE" in
 --build-only) ;;
 --debug) lldb -- "$APP_OUTPUT/Contents/MacOS/SyntaxDevelopment" ${ARGS[@]+"${ARGS[@]}"} ;;
 *) /usr/bin/open -n "$APP_OUTPUT" --args ${ARGS[@]+"${ARGS[@]}"}
    case "$MODE" in --verify) sleep 1; pgrep -x SyntaxDevelopment >/dev/null ;; --logs|--telemetry) /usr/bin/log stream --info --style compact --predicate 'process == "SyntaxDevelopment"' ;; esac ;;
esac
