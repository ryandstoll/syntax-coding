#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export CLANG_MODULE_CACHE_PATH="$ROOT_DIR/.build/ModuleCache"
swiftc -parse-as-library Sources/Syntax/Models/Record.swift Sources/Syntax/Models/ResearchDirectory.swift Sources/Syntax/Models/PersonRole.swift Tests/Desktop/ResearchDirectoryTests.swift -o .build/ResearchDirectoryTests
.build/ResearchDirectoryTests
