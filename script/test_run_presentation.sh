#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export CLANG_MODULE_CACHE_PATH="$ROOT_DIR/.build/ModuleCache"
swiftc -parse-as-library Sources/Syntax/Models/Record.swift Sources/Syntax/Support/RunPresentation.swift Tests/Desktop/RunPresentationTests.swift -o .build/RunPresentationTests
.build/RunPresentationTests
