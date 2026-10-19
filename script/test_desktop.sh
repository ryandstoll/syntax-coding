#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export CLANG_MODULE_CACHE_PATH="$ROOT_DIR/.build/ModuleCache"
export SWIFTPM_MODULECACHE_OVERRIDE="$ROOT_DIR/.build/ModuleCache"
FLAGS=(--scratch-path "$ROOT_DIR/.build" --cache-path "$ROOT_DIR/.build/cache" --config-path "$ROOT_DIR/.build/config" --security-path "$ROOT_DIR/.build/security")
swift build "${FLAGS[@]}"
BUILD_DIR="$(swift build "${FLAGS[@]}" --show-bin-path)"
swiftc -parse-as-library -I "$BUILD_DIR/Modules" Sources/Syntax/Models/Record.swift Sources/Syntax/Support/DesktopTable.swift Tests/Desktop/DesktopTableTests.swift "$BUILD_DIR/EighthClimeDesign.build/"*.swift.o -o "$ROOT_DIR/.build/DesktopTableTests"
"$ROOT_DIR/.build/DesktopTableTests"
