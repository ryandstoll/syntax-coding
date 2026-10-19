#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
mkdir -p .build/ModuleCache
swiftc -module-cache-path .build/ModuleCache -parse-as-library Sources/Syntax/App/AppEnvironment.swift Sources/Syntax/Updates/UpdateAccess.swift Tests/UpdateAccessChecks.swift -o .build/UpdateAccessChecks
.build/UpdateAccessChecks
