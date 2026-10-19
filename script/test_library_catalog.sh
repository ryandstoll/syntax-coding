#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build/LibraryCatalogChecks
swiftc -module-cache-path .build/ModuleCache Sources/Syntax/App/AppEnvironment.swift Sources/Syntax/Models/Record.swift Sources/Syntax/Stores/LibraryCatalog.swift Tests/LibraryCatalogChecks.swift -o .build/LibraryCatalogChecks/check
.build/LibraryCatalogChecks/check
