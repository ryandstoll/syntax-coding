#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build/ModelChoicesChecks
swiftc -module-cache-path .build/ModuleCache Sources/Syntax/Models/Record.swift Sources/Syntax/Support/ModelChoices.swift Tests/ModelChoicesChecks.swift -o .build/ModelChoicesChecks/check
.build/ModelChoicesChecks/check
