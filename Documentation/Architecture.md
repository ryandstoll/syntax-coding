# Syntax architecture

This is a new application. The shared Verbatim design system, the pinned lossless sentence function/configuration, third-party runtime dependencies, and the agreed reference contracts are reused; the existing Gloss application implementation is not.

The native SwiftUI process owns windows, navigation, form drafts and transient selections. One child Python process communicates over local stdin/stdout JSON RPC. One asyncio event loop owns SQLite mutations. Concurrent coding processes return independent results to that writer; they never open the research database.

SQLite is authoritative. Immutable text/source/request/response assets use content-addressed SHA-256 storage, atomic file creation, and verified reads. SQLite WAL/full synchronous writes and a per-library writer lock protect durable progress. Frozen source/codebook/assessment tables reject updates/deletes; mutable statuses and explicit result selections are separate. Model outputs are never repaired.

The reference schema has three implementation support tables:

| Table | Columns | Purpose |
|---|---|---|
| prepared_inputs | preparation_id FK, block_id FK, input_order integer, input_asset_id FK; composite preparation/block key | Preserve exact canonical prepared input strings independently of request assembly. |
| settings | key text primary key, value_json text | Library-local model/concurrency/CLI preferences without credentials. |
| import_receipts | id primary key, transcript_revision_id FK, source_asset_id FK, source_path text, created_at timestamp | Preserve each import’s raw source artifact and original location. |

Run selection is per project/transcript/dimension target. Task selection chooses an original assessment or an attributed manual revision. A later partial rerun never silently borrows assessments from an earlier target. Experiments use the same scheduler but separate condition/run identity and history.

A fresh CLI process gets the full saved master prompt followed by two LF characters and exact input text, on stdin. Read-only sandbox, explicit model/reasoning, fixed empty coding directory, supported optional-context/tool exclusions and per-attempt runtime paths are recorded. The CLI owns auth. Smoke tests contain no participant content and have separate usage/timing. Automatic caching keeps required context stable; it neither reuses sessions nor shares assessments.

The library has no dependency on original import folder locations after a verified import. Imported preparations retain required files as managed assets and preserve the original manifest separately from Syntax’s ingestion metadata. Source speaker IDs, block/sentence labels and internal UUIDs have distinct purposes. Imported-label identities are namespaced to avoid conflating unrelated sources.

Normal launches use the saved library, defaulting to `~/Library/Application Support/Syntax/Libraries/Research.syntaxlibrary/`. An optional legacy development library is local-only and excluded from Git. Use `--library <synthetic-path>` explicitly for isolated QA. No Gloss data is loaded automatically.


## iCloud libraries (0.8.0)

Schema 4 adds run ownership and an immutable per-record replication graph. The native CloudKit transport uses Syntax's separate container, private custom zones and invited shares. Research database writes remain on the existing single event loop. Each Mac retains a local database; no live SQLite file is placed in a file-sync folder. Coding remains on the originating Mac, enforced below the interface in dispatch, recovery and run control. See [iCloud Libraries](iCloud%20Libraries.md) for the storage, conflicts, credentials, reservations, backup and verification contract. Statistical export contract 1.3 adds the originating device ID/name to Runs; scientific assessment fields and the six-field per-target JSONL are unchanged.
