# Syntax implementation contract

Version 1.0 · 16 October 2026 · Development specification, not a statement that the app is implemented.

This contract makes the five implementation decisions concrete. It describes the intended Syntax, using the agreed mockup and workflow. Existing app behavior is not authoritative where it conflicts with this contract. `schema.sql` defines the new-library reference schema; `Export Contract.json` defines exact export columns; `verify_contract.py` exercises the relational examples. This is not an upgrade migration for an existing database.

## Product boundaries

Syntax imports, prepares, codes, stores, browses, and exports transcript data. Transcript preparation is an internal function, with no separate Folio area, app dependency, or user-facing subsystem. The Verbatim design system governs the native interface.

Coding supports many participants, many sessions per participant, many transcripts, and many dimensions. Codebook Studio creates dimensions and manages codebooks and prompts; execution settings belong in coding setup and reusable configurations. There is no mandatory human review or assignment approval. Structural validation permits use of model results but does not establish scientific correctness. Optional manual coding, revisions, flags, and notes preserve provenance.

Coding descriptives show frequencies and outcomes within a chosen scope, with source drilldown. Processing counts and performance belong in Runs/Queue. No session completion matrix. Downstream statistical analysis and interpretation belong outside Syntax. Experiments have their own history, separate from ordinary Runs, while sharing the execution engine and storage tables.

## 1. Database schema and identities

### Types and common conventions

- Internal IDs are generated UUIDs stored as TEXT; source IDs and visible codes are separate fields. UUID identity never depends on a filename or display name. Example tests use short readable IDs instead of UUIDs.
- Required columns are `NOT NULL` in `schema.sql`; other fields are optional. Missing values use SQL NULL, never guessed values, zero counts, or an empty outcome.
- Timestamps are UTC RFC 3339 text with milliseconds; date-only fields are ISO `YYYY-MM-DD` and never converted through a timezone. Session local timezone is an optional IANA identifier. Durations and media positions are nonnegative seconds stored as REAL. Sequence/ordinal fields are positive INTEGER, starting at 1.
- Text is preserved without Unicode normalization or trimming. Hashes are lowercase SHA-256 of the specified UTF-8 bytes or original file bytes. JSON fields use a versioned typed structure, not arbitrary undocumented metadata.
- Character spans use zero-based Unicode code-point offsets, exclusive end, relative to the exact block or passage string. Swift must use a code-point adapter, not UTF-16 or grapheme offsets. Imported offset conventions are retained and converted only by an explicit, verified adapter.
- Default deletion is archive. Frozen source, preparation, request, attempt, codebook, prompt, assessment, assignment, and export records are retained. No cascade that deletes evidence or prior results.

### Research records

| Record | Exact fields beyond identity/time fields | Relationship and use |
|---|---|---|
| Project | project_code, name, description, external_reference | One research project; required code/name. |
| Person | display_name, role, external_reference, notes | One person across projects and sessions; pseudonyms supported; no legal name requirement. |
| Project person | project, person, project_person_code, role, cohort, enrolled_on, withdrawn_on, notes | Many projects per person; project membership and project code; legacy role values retained for history only. Current Participant/Guide is edited on the person. Code remains unique within project/legacy role. |
| Organization | organization_code, name, external_reference, organization_type, industry, location, notes | One persistent organization, without assuming it is an employer. |
| Project organization | project, organization, role, starts_on, ends_on | Multiple organizations and multiple roles: sponsor, research partner, employer, or a custom role. |
| Affiliation | person, organization, role, job_title, department, starts_on, ends_on, notes | Dated person–organization relationship; overlapping relationships allowed. |
| Session type | name | Editable controlled list; referenced types archive instead of disappearing. |
| Session | session_code, title, session_type, occurred_on, started_at, time_zone, duration_seconds, external_reference, notes | One interaction; session type belongs here, never on a batch run. |
| Session person | session, person, role, participant_session_number | Participant/guide/other; explicit session membership. Sequence number is per participant, not assumed from dates. |
| Project session | project, session | A session may be associated with more than one research project. |

IDs/codes, project membership, roles, cohort, session number, date/type, and dated affiliations are the initial non-name research fields. No demographic or contact fields are required. As approved in the research-record update, projects may define optional text, number, date, single-choice, and multiple-choice fields for people, organizations, project memberships, affiliations, and organization/project relationships. Every definition has a stable export name and fixed project/location/type; labels and unused choice options remain editable. Values are project-scoped and never added to coding prompts. Optional existing source metadata is preserved; unmapped fields remain visible as source metadata rather than acquiring invented meaning.

Before model coding: choose one research project for the run; link every imported transcript to a session; identify each used speaker; map participant speakers to people in that session/project; select at least one dimension/version/configuration. Dates, organization, cohort, job title, and session type may be unknown and do not prevent coding. Unknown roles or ambiguous source structure do prevent coding. A guide may be a session-local labeled speaker without a persistent person link; the UI makes this visible.

### Transcript and preparation records

A session has one or more logical transcripts. Each transcript has append-only source revisions. Each source revision has one or more append-only preparations. A corrected word, changed order, speaker correction, or changed segmentation cannot mutate a preparation used by a run.

- `transcripts`: session, visible transcript code, title, optional source namespace/external ID, explicit current source revision.
- `transcript_revisions`: revision number, original source asset, content hash, format, adapter/version, source metadata, source modified time if supplied, optional media hash.
- `speakers`: revision-specific source ID/label, role, optional persistent person. These are part of preparation identity once frozen.
- `passages`: exact text in edited document order, speaker, optional source turn ID, ordered source segment IDs, timestamp label and optional recording times/link availability.
- `preparations`: revision number, engine ID/version/hash, configuration, frozen integrity manifest, content hash, imported-preparation marker, integrity result.
- `blocks`: exact text, speaker, sequence, labels, timestamps; `block_sources` records the lossless source span mapping and any deterministic join separator.
- `sentences`: block, sentence label, sequence, exact text, start/end offsets. Sentence labels are scoped to their block; block labels to preparation. Database UUIDs avoid collisions when labels recur. `preparations.source_transcript_id` preserves the exact transcript identifier used in the prepared coding inputs; the legacy v1 model contract returns that identifier and the focal block label. New v2 requests omit both; Syntax links the response through its task and attempt records. Research exports use the internal transcript UUID plus this explicit source identifier, and internal block/sentence UUIDs plus original labels. Never rewrite supplied prepared IDs to fit database IDs.

Preparation merges consecutive contributions by the same speaker until the speaker changes, retaining acknowledgments, repetitions, hesitations, unfinished speech, whitespace, and document order. Segment joins preserve Verbatim's recorded leading separator, defaulting to the documented single space only when absent. Joins between separate adjacent same-speaker turns use a single newline; the separator is recorded. The full block must be reconstructable from its source mappings. No model performs preparation.

Use the existing lossless preparation algorithm as the initial implementation baseline: engine 1.0.0, blank-English spaCy 3.8.11 rule sentencizer, exact punctuation configuration, and the existing whitespace partition rule. Pin and hash the engine and dependency/configuration snapshot. The sentence partition covers each eligible participant block completely without overlaps/gaps; concatenating sentence spans reproduces the block. An engine/dependency change creates a new preparation revision after fixture verification; no silent fallback to a macOS tokenizer. The packaged engine is internal to Syntax.

Imported verified prepared folders keep their blocks, sentences, labels, canonical order, exact input text, and original hashes. Validate the workbook/JSONL/individual files/manifest mechanically before accepting. Missing source copies are recorded as unavailable; never reconstruct an original source. For imported preparations, source-span links may be unavailable; block/sentence integrity remains mandatory. Changing context counts creates a new input/configuration snapshot using the same locked blocks, not new segmentation. The initial adapter supports the supplied preparation format; another format needs an explicit adapter/version.

The prepared-folder adapter requires `Prepared Transcript.xlsx`, `Coding Inputs.jsonl`, `Individual Inputs/`, and `Preparation Manifest.json`. A master prompt imported from that folder must also exist exactly as referenced; otherwise select an existing Studio prompt explicitly, never reconstruct the missing prompt. Check manifest completion/integrity checks and all declared required hashes. JSONL is canonical input order: every eligible participant block appears exactly once, no transcript/block identity is duplicated, individual file numeric prefixes and exact contents agree, and workbook identities/order/full text/sentence IDs/spans agree. For the supplied LOC method, each input contains the entire focal response and only the immediate preceding block. Verify this using the versioned renderer/parser. Missing/ambiguous text or a truncated workbook value without its full canonical companion blocks import rather than being repaired. Ignore unrelated files; no file-derived instructions enter the coder. Read a declared original source only to verify its hash when present; absence is recorded separately from prepared-data integrity.

The `research-text-v2` adapter (2.0) accepts UTF-8 text/Markdown with indented optional `---` metadata delimiters, parenthesized/bracketed speaker timestamps, inline `Speaker: speech`, and separate speaker headings. Timestamped parsing uses timestamped headings, never uppercase speech as a heading. Bare arbitrary names require an explicit speaker list because they cannot be distinguished reliably from speech. The import sheet offers format/speaker controls, recheck, and paginated access to every parsed turn, with source line numbers. The user confirms the detected speakers/turns before preparation. Each text passage is an exact original source slice; original bytes, adapter version, parse options, hash and code-point spans are retained in provenance. Two line endings delimit turns when available (matching v1); a single line ending also works. Extra response whitespace stays intact. Existing preparations and frozen requests are not rewritten. New text revisions retain the prior text source identity namespace.

Text parse diagnostics name the file, line, excerpt and corrective action. No unlabeled preamble or empty turn is silently dropped. A preview fingerprint pins source bytes, parsed structure and text options; changes require recheck before import. Batch items retain independent errors and completed status: ready files can import while failures stay visible/retryable, and successful files are not resubmitted. Done may leave unresolved items and continue with the successful preparations. Research transcript fixtures remain local/ignored; committed tests use fictional text only.

### Dimensions, codebooks, prompts, configurations

A dimension has a stable key (e.g. LOC), name, description, and optional saved draft. `New dimension`, `New version`, `Duplicate dimension`, and `Restore as new version` are explicit actions. A dimension duplicate gets a new key and identity. Rollback never changes an old version.

A saved codebook version contains the complete original document plus ordered code keys, labels, definitions, inclusion/exclusion rules, and examples. A prompt version references one exact codebook version and stores the complete master prompt, output schema, assignment ordering rule, and compatible method. Both are immutable snapshots. Publishing means making a version available for use; it is not a scientific approval claim. A changed code definition requires a new codebook version; a changed instruction requires a new prompt version. A prompt-only change may reuse a codebook version.

For imported full prompts, preserve bytes exactly. Code IDs/version/schema/method compatibility must be explicitly supplied or mechanically verified; do not use a model to infer or rewrite the codebook. Structured Studio authoring may generate a prompt only as an explicit new version, shown in full before use. The complete embedded codebook must agree with its linked codebook snapshot.

Reusable execution configurations are immutable, versioned records: prompt version, provider/mechanism, exact requested model, explicit reasoning, requested service tier when supported, method JSON, execution JSON, and content hash. They are managed from run setup/Settings, not inside Codebook Studio.

Each project lists permitted codebook versions and one default per dimension. Project policy concerns codebook versions, not approval of every output. A run must use a permitted version; offer an explicit project policy edit when needed, with no silent version substitution. No blanket review gate.

### Runs, attempts, results

One ordinary run belongs to one project and may include many participants, sessions, transcripts, and dimensions. A run target is one immutable preparation × dimension × configuration within that run. A task is one eligible focal block in one target. Each attempt belongs to exactly one task, except synthetic smoke attempts, which belong to the run but have no participant task.

- Run IDs distinguish reruns even with identical settings. Changing settings never edits an earlier run. `rerun_of_id` documents the relationship.
- A target is unique within its run by preparation/dimension. To compare two configurations of the same dimension, use separate runs or experiment conditions.
- One task has at most one accepted original model assessment. Retries share the task ID but have distinct attempt/session IDs. Assessment IDs are separate from model-visible block IDs.
- A valid assessment has one of the three exact outcomes. Assignments are ordered and reference version-specific codes; `assignment_sentences` preserves exact focal sentence order.
- Repeated codes are legal with distinct evidence sets. The unique identity is assignment ID, not assessment/code. Reject duplicate code–sentence-set pairs within one assessment.
- Save original output before validation. Accepting an assessment and all its assignments/evidence links is one database transaction. No received output is edited to pass validation.
- `task_selections` identifies the chosen original/manual revision within a task. `result_selections` chooses one run target per project/transcript/dimension. Selection is not approval.

### Reruns and selected results

The first ordinary target for a project/transcript/dimension becomes selected automatically when processing finishes and at least one valid assessment exists, including a run with failures; missing tasks stay visibly missing. This needs no assignment review. A later rerun stays separately available until the user chooses `Use these results` for that transcript/dimension, or checks `Use completed rerun results` during setup. That setup option defaults off. The selection event is recorded. An older preparation's selected results stay selected after importing a new source revision; the UI indicates the newer source exists.

Switch the entire transcript/dimension target, not individual successful blocks from several reruns. Never fill a failed block with an older run's result silently. Historical views may show multiple targets, but descriptives/export either use the selected set or keep explicit run/condition identifiers. Different codebook versions remain distinguishable.

Manual coding can create an independent manual run over a selected preparation/codebook, without a model, prompt, or coding request. Its run has `execution_mode=manual`; target configuration and task request assets are NULL. Saving a valid manual assessment selects it within its task. Revising an existing model/manual assessment appends a child assessment under the same task with author/reason, and explicitly selects it on Save. The original request status/history is retained; manual work never converts a request failure into a model outcome. Notes and flags never exclude results automatically.

### Transaction invariants beyond SQL

`schema.sql` supplies foreign keys, basic checks, and uniqueness. The application writer must additionally reject: cross-project run targets; a block outside its target preparation; a sentence outside the focal block; a speaker outside its revision; a code outside the target codebook; a configuration/prompt/codebook/dimension mismatch; selection of a target for another transcript/project/dimension; selecting an assessment from another task; annotations/revisions across tasks; invalid or incomplete sentence partitions; inconsistent outcome/assignment counts; duplicate code–evidence sets; multiple project defaults for the same dimension; and mutation of frozen records. Creating frozen parents and children occurs in one transaction. Validate before committing, and verify again when importing/restoring/exporting. These service checks are implementation acceptance tests, not claims of protection from this reference DDL alone.

## 2. Verbatim import contract

### Current formats: verified from source

| Source | What it actually supplies | Syntax mapping |
|---|---|---|
| Portable directory `Project.json` | `schemaVersion=1`, `id`, title, source filename/hash, media metadata, segments, speakers, turnOrder, timestampLabels, optional draft, freeform metadata | Preferred current import; preserve original bytes and source recording ID. `Project.id` is a recording identity, not a research project. |
| Speakers | UUID, name, role (Participant/Interviewer/Other/Not assigned) | Revision speaker ID/label; Interviewer maps to guide. Names only suggest person matches for confirmation. |
| Segments | UUID, turnID, text, speakerID, leadingSeparator, optional untimed marker, times | Rebuild turns and document order exactly; retain source segment IDs. No alphabetical/time sort overriding edited document order. |
| `turnOrder`, `timestampLabels` | Optional edited order and user display times | Honor edited order. Preserve display labels separately from original media times. |
| `sourceHash` | Hash of source media | Store as media provenance; it is not the edited transcript revision hash. |
| `revisions` | Generated transcription snapshots | Preserve in original artifact; do not assume the latest generated snapshot contains subsequent manual edits. Import current project segments. |
| Ordinary JSON export | `schema_version=1`, title, source_hash, language, ordered passages; each has segment_ids, turn_id, text, optional speaker label/times/recording_link | Does not include recording ID, stable speaker ID/role, or project.metadata. Require role/person mapping; generate Syntax identities. `language=en-US` is hardcoded by current exporter, so retain as declared source metadata, not detected language. |
| Research text export | Optional key/value header, participant label, speaker-labeled turns and optional timestamps | Existing compatible path; no guaranteed recording/speaker/turn UUIDs. Preview parser interpretation; confirm unknown roles and identity. |

Regular JSON can be filtered by favorites, omit speakers, or contain segment rather than turn rows. Syntax cannot prove completeness from that format. Mark it `completeness not established`, show the passage/speaker preview, and let the user confirm it is the intended transcript. If speaker labels were omitted, require a usable corrected source rather than guessing speakers. Segment rows are merged mechanically by the confirmed speaker mapping. A file is not treated as a complete portable project merely because it has JSON syntax.

Portable directories do not need media to code: import and hash Project.json independently, mark media unavailable if absent. Do not copy large recordings by default. If media is deliberately retained, validate its media hash and store it as a managed asset. Reject external path traversal/symlink escapes and never execute anything from an imported package. Existing valid Verbatim portable exports include media, but Syntax does not make transcript coding depend on it.

### Import steps and failure rules

1. Detect the format by structure/version; preserve original bytes. Unknown incompatible major versions stop with a useful error. Additive unknown metadata is preserved.
2. Validate unique source IDs, speaker references, finite/nonnegative recording times, turn consistency, and complete declared edited order. Preserve text exactly. An unresolved fullTextDraft blocks final import until the user chooses the saved applied transcript or applies the draft in Verbatim; never guess which text was intended.
3. Preview each file with its transcript, session, participant/guide mappings, project, date/type, and warnings. Batch defaults are conveniences; every transcript can override them. No batch-wide session type.
4. Map known source identities; use names and metadata as suggestions only. Never merge people by name. A portable recording ID maps to a Syntax transcript, not automatically to a participant, session, or research project.
5. Freeze a source revision and prepare mechanically; show only actionable issues. Hash and validate before making it available to run setup. Metadata corrections to people/projects need no recoding; changes affecting source/speaker/segmentation/context require a new frozen source/preparation/input snapshot.

Duplicate policy:
- Same known source ID + identical content fingerprint: reuse revision/preparation; do not duplicate or recode.
- Same known source ID + changed ordered text/speakers/order: create new transcript revision; retain old revisions/results.
- Changed research metadata only: retain import receipt/raw asset and offer updating mapped research fields, without new segmentation.
- No stable source ID: identical raw bytes suggest a duplicate; require confirmation if identity could refer to a different session. Do not merge different sessions just because their words or media hash match.
- A Verbatim portable project imported into Verbatim itself currently receives a new Project.id. Syntax must offer `Link to existing transcript` for these cases; never assume that ID survives transfers. Conflicts produce a choice, not an automatic replacement.

The transcript content fingerprint is SHA-256 of canonical JSON containing source format adapter version, ordered speaker source keys/labels/roles, ordered passage text/source identities/timing labels and recording times. Use sorted object keys, UTF-8, no insignificant whitespace, no Unicode normalization, and no filename/import time. Persist exact canonical bytes. The source asset hash remains a separate raw-byte hash.

### Proposed Verbatim enhancement; optional, not a Syntax dependency

Add a transcript-only versioned handoff with stable recording identity, explicit export revision/content hash, speaker IDs/roles, ordered turns/segment references and exact text, plus optional research metadata. A portable transfer should retain an origin identity even if Verbatim creates a new local library ID. Export session/project/person reference identifiers as namespaced optional references, never mandatory links into a Syntax database. Include format/schema version and exporter version. All research fields may be absent; Syntax remains able to complete them. This is a separate Verbatim change, not included in this specification's implementation work.

### Implemented companion handoff · October 17, 2026

Verbatim 0.18.0 build 40 implements `verbatim-transcript-handoff` schema 1 and optional structured research fields. Syntax's companion importer validates the canonical content/research hashes, stable origin/version identities, speaker roles, edited order, timing and source references. Originals and de-identified versions remain distinct transcripts. Confirmed metadata-only re-imports retain receipts and reuse preparation; earlier frozen results are preserved. Exact reference suggestions require confirmation; names never merge people. Existing portable imports additionally honor `originRecordingID` when present.

The native file-open path and import preview are implemented; direct opening requires `SyntaxTranscriptHandoffVersions=[1]` in the app bundle. The release script declares it. Compatible isolated QA succeeded; production installation of the companion and Apple submission/publication of Verbatim build 40 are pending. The format and compatibility rules are documented in the Verbatim repository's `Documentation/Transcript Handoff.md`. This companion work does not introduce a live connection or mandatory external database IDs.

## 3. Execution contract

### Mechanism and connection

Initial provider: installed official Codex CLI through its managed ChatGPT sign-in. Use documented app-server account/model discovery and login surfaces where supported; a fresh non-resumed `codex exec` process for each assessment/retry. Do not extract tokens, call a private ChatGPT endpoint, reuse assessment threads, or silently fall back to a billed API. Other providers remain explicit future adapters/conditions, not fake model options.

Local inspection on 16 October found `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex`, version `0.162.0-alpha.17.2`; `codex login status` reported ChatGPT sign-in. `exec --help` exposes explicit model, config overrides, read-only sandbox, working-directory, ephemeral session, JSON events, last-message file, output schema, and ignore-user-config options. This proves executable/options/auth presence, not model access, successful inference, or safe isolation at configured concurrency. No inference was performed to write this contract. Freeze binary hash/version and adapter version per run; do not update during an active run.

Official documentation supports app-server managed login/account discovery and noninteractive structured execution. This is a local personal-app integration. The documentation recommends the newer Sign in with ChatGPT integration for migration; no claim is made here that Syntax has registered its own OAuth client or that every account has every model. A future auth mechanism change is a distinct adapter with verification, not a silent replacement.

### Frozen configuration and requests

Initial default: exact model `gpt-6.1-sol`, reasoning `high`, one preceding block, zero following blocks, one focal response, shared concurrency 8. Eight is an editable default, never a maximum. Concurrency is any positive integer representable by the implementation, validated before allocation; no UI slider cap. Available models/reasoning settings come from the connected provider and capability check. A saved configuration retains its exact strings even if later unavailable.

`method_json` version 1 fields: `id`, `version`, `preceding_blocks`, `following_blocks`, `eligible_role` (participant), `focal_responses_per_request` (1), `boundary` (transcript), `input_renderer_id`, `input_renderer_version`. Block counts are nonnegative integers and count every speaker block. Context is computed from the locked preparation sequence before scheduling; clip at transcript boundaries. Different methods need compatible prompt versions. Do not automatically rewrite an imported LOC prompt to fit a different context window.

`execution_json` version 1 fields: `adapter_version`, `schema_enabled` (true), `retry_additional_attempts` (2), `retry_delays_seconds` ([10,30]), `attempt_timeout_seconds` (1800), `cache_strategy` (automatic_stable_context), `security_profile_id`, `security_profile_version`. Timeout starts at process launch, includes CLI transport retries, and is configurable before freezing. Temperature/top-p/seed/token ceilings and tier appear only if the provider exposes and supports them; unset means provider default, recorded as such rather than guessed. Concurrency lives on run/experiment condition, not inside codebook versions.

Complete coding request bytes = exact complete UTF-8 master prompt + two LF characters + exact UTF-8 `input_text`. Save and hash before dispatch, send only these bytes on stdin with the stdin-only prompt form. No extra coordinator instructions, filenames, participant profile, prior output, scheduling, caching, or consolidation advice in the coding request. Include the full embedded codebook every time. Preserve schema and required authentic system/developer/security context separately in the audit snapshot.

Store allowed codes and outcome/schema/ordering constraints with the prompt. Legacy `syntax-assessment-v1` six-field assessment contract is `transcript_id`, `focal_block_id`, `dimension_id`, `codebook_version`, `outcome`, `assignments`; each assignment contains exactly `code` and `source_sentence_ids`. Current `syntax-assessment-v2` contains exactly `dimension_id`, `codebook_version`, `outcome`, and `assignments`. New model runs require a compatible prompt with `Coding contract: syntax-assessment-v2`. The schema is frozen with the prompt/run target; old requests and responses retain the v1 contract. No request correlation ID is sent or echoed. Imported preparations retain their original canonical input assets; v2 inputs are rendered mechanically from the locked blocks and sentence spans. Generic speaker labels are scoped to one request; names in source speech are not removed.

### Isolation and preflight

All coders use one fixed empty working-directory path outside research libraries under the app environment’s Coding Context folder (legacy runs retain their original library path), read-only to coder tools; verify it is empty. Requests, schemas, diagnostics, temp/runtime files, and final responses live outside it, in separate per-attempt locations. Run exec ephemerally. Use a version-specific, tested capability profile to disable optional memory/project instructions, skills, integrations, web access, delegation, and model tools, retaining required security controls. Do not equate read-only filesystem access with absence of readable files or absence of tools. Do not rely on a prompt asking the model not to browse as the isolation control.

The documented `log_dir` and `sqlite_home` overrides are candidates for separate attempt runtime paths, alongside per-process TMPDIR and ephemeral sessions. The documented `forced_login_method=chatgpt`, `memories.use_memories=false`, `memories.generate_memories=false`, and explicit reasoning override are candidate profile settings. These keys still require validation against the actual installed CLI; documented availability is not an executed capability test. Supported overrides/options must be discovered/verified, including how CLI-owned runtime/log state can be separated while using CLI-managed auth. Do not copy credentials into each attempt or invent directory/cache flags. Keep the exact launch argument vector and sanitized environment allowlist with the run. An illustrative command is not sufficient proof of isolation; enabling production coding requires the capability tests below. Unsupported isolation is a visible preflight block, not an undocumented relaxation.

Before participant dispatch: validate inputs/project policy/hashes; confirm exact model/reasoning; run N independent synthetic requests concurrently at the requested concurrency N using the same mechanism/schema/security profile; validate responses and unique locally recorded synthetic attempt/session identities (v1 alone echoes synthetic IDs); verify observed session uniqueness, tools/context configuration and settings. Smoke inputs contain no participant content and their timing/tokens are separate. When conditions use several model/prompt-schema combinations, preflight each distinct combination sequentially using the run limit. For very large N, show the number of synthetic requests in setup; do not substitute a lower tested concurrency silently. Cache successful capability diagnostics locally, but every frozen run records its own connection smoke tests.

This contract does not assert that a synthetic test can prove semantic coder independence. Independence is enforced through fresh processes/sessions, isolated requests, and audited execution configuration; the tests verify the observable mechanism.

### Scheduler, interruption, failures

One coordinating writer/process owns an active run. The global Queue executes one run at a time by default; within that run a single shared N-slot pool spans all transcripts/dimensions/retries. No N-per-transcript multiplication. Experiment conditions/repetitions execute sequentially, each with its declared N; ordinary jobs wait in Queue. This preserves the intended concurrency condition in throughput comparisons.

Freeze target order as selected transcript order, then selected dimension order; within each target preserve canonical JSONL focal order. Dispatch the next eligible task in this frozen order when a slot opens; skip retry tasks until their backoff deadline, without blocking ready tasks. Completion order never changes exported order. Count a slot from process launch until process termination; a received response does not free a still-running process's slot.

Task statuses are exactly Pending, Running, Valid, Request Failed, Validation Failed. Run states are defined in `schema.sql`; completed means no Pending/Running tasks. Completed with failures remains distinct from a fully successful run. UI wording can say Completed/Request failed/Invalid response, but must not imply scientific verification.

- Transient transport/no-response failures: initial attempt plus at most two fresh retries, identical request/settings. Retain each attempt. CLI-internal transport retries are additionally recorded where exposed, never misreported as separate fresh assessment sessions.
- Received response failing validation: record Validation Failed, preserve it, continue; no automatic recoding/JSON repair. Never turn a failure into No Applicable Code or Insufficient Evidence.
- Authentication/model-access/persistent service failure: stop new dispatch; preserve active output and mark run Blocked. Resumption requires the same frozen condition and restored capability, not a model substitution.
- Rate-limit exhaustion: pause/block and show provider reset availability. No automatic tier/model/mechanism switch. Respect explicit retry-after; record wait intervals.
- Pause: stop dispatch and let active attempts finish; then Paused. Resume revalidates successful outputs and hashes and dispatches only Pending tasks. Final failures remain final.
- Cancel: stop dispatch; offer drain or stop active attempts. A force-stopped attempt is interrupted, not a fabricated outcome. Retain pending tasks; cancelled runs may be explicitly continued under the same condition.
- App crash/restart: acquire exclusive owner lock; verify old children are gone or reattach monitoring, never duplicate dispatch. Recover saved finals, validate once, reconcile transactions. Return unrecoverable interrupted tasks to Pending. Never resume/fork a Codex session. Missing artifact integrity blocks instead of silently treating a recorded success as pending.
- Retry final failures is an explicit new linked run over only those tasks; no automatic rerun of successes. Log unprocessed tasks as such, without inventing assessments.

### Response validation

Parse exactly one JSON object; reject duplicate JSON keys, trailing objects, fences, malformed JSON, extra/missing fields. Check identities, dimension/version, allowed outcomes/codes, nonempty distinct evidence IDs in focal source order, no duplicate code–evidence pair, and exact configured assignment ordering. Codes Assigned requires assignments; other outcomes require none. Repeated codes with distinct evidence are retained. Sentence IDs resolve only in the focal block. Save the original final bytes; do not sort, remove fences, change fields, or use another model during validation.

For the supplied LOC-0.3-P1 prompt, order by earliest supporting sentence position, then codebook-listed code order, then the remaining supporting sentence positions lexicographically. Store this as `loc-source-code-remainder-v1`; never alphabetize code IDs. Other prompt versions require an explicit supported ordering rule before activation.

### Timing, tokens, caching, costs

Record dispatch/start/finish, monotonic duration, session/request ID, exit status, raw/events/diagnostics assets and paths immediately per attempt. Persist events before publishing progress. Run participant wall time is first participant start to final participant finish, including overlapping/wait periods; summed participant attempt durations is separate. Record preflight/smoke, consolidation/export, backoff, rate-limit/connection waits, and interruptions as separate intervals. Overlapping intervals must not be naively added as wall-clock phases.

Usage is nullable input, cached-input, output, reasoning-output, with original provider counters attached. Cached input is a subset of input; reasoning is a subset of output. Do not add these four numbers to produce a total. Aggregates identify measurement coverage (# measured attempts / # attempts); a partial sum is never presented as a complete total. Cached share is computed only over attempts with both input/cache measurements and labeled with its coverage. Synthetic usage stays separate. No dollar estimate for ChatGPT subscription processing; actual incremental API cost is unavailable/not separately reported, never $0. Future explicitly enabled billed adapters require rate/currency/date provenance.

Use automatic caching with a stable master prefix, schema, context/tool configuration, fixed empty directory and explicit settings. Runtime/session IDs and authentic environment may still vary. No guarantee the codebook was cached. Explicit cache-key/retention controls are unavailable for the initial CLI adapter unless separately documented and verified. No shortening codebooks or sharing sessions for caching.

## 4. Results and export contract

### In-app behavior

Coding Results has Assessments, Assignments, and Descriptives. Project/participant/session/dimension/version/run filters define scope. Inspector shows exact focal text, referenced sentence spans, context, source revision and configuration. An assessment is one block/dimension evaluation, not one code assignment. Code frequency counts distinct assessments containing the code; assignment frequency counts actual returned assignments and is labeled separately. Outcome counts include the three outcomes; missing/failed work is shown separately and never placed in an outcome denominator. No cross-dimension totals labeled distinct responses unless deduplicated by block explicitly.

Default scope uses project result selections and task selections. Experiment results are excluded from ordinary selected results unless the user explicitly chooses a condition's target. Multiple versions/conditions shown together are grouped/labeled; no unmarked pooling. There is no approval column or mandatory review step. Flags/notes are optional, do not imply exclusion, and export with their own provenance.

### Statistical data package 1.0

Primary export is a directory/ZIP with UTF-8 CSV tables, `Data Dictionary.json`, `Import.sps`, and `Export Manifest.json`. Default exports detailed selected assessments and assignments, exact sentence evidence, task status and run/version IDs; supporting relational metadata includes only referenced records. No mandatory frequency, session–dimension summary, or derived participant score tables. Optional descriptives export is separate and labeled; processing logs/raw requests are optional audit additions, not mixed into assessment outcomes.

Exact table names, row grains, column order/types/null rules and key references are in `Export Contract.json`. Analysis IDs are the Syntax IDs, with source labels included separately. Assessment rows retain run/target/preparation/codebook/prompt/configuration provenance. Preserve No Applicable Code and Insufficient Evidence rows with zero assignments; task-status rows preserve missing/failed/cancelled work. Evidence is one sentence per assignment-evidence row, not a comma list as the sole relationship. Project/organization relationships remain separate tables so multiple affiliations do not multiply assessment counts.

Supporting Text is constructed mechanically. Adjacent selected sentences form one exact continuous source slice. Nonadjacent spans appear on separate lines, without inserted omitted text; the evidence table preserves span boundaries/offsets. Use LF between nonadjacent spans and never trim spans. Duplicate codes with different evidence stay separate. Full focal text is exact block text.

CSV uses RFC 4180 quoting, CRLF record separators, UTF-8 BOM, and explicit data-dictionary types. IDs/dates/timestamps are text. Empty CSV fields represent missing optional values; source text empty strings and null distinction are preserved in canonical JSONL companions. Never prepend apostrophes or mutate transcript content to evade formulas. CSV opened directly in a spreadsheet is not a typed format: recommend the XLSX export for Excel and generated import syntax for statistical programs.

Generate SPSS syntax with explicit field order/types, string widths/encoding, value labels, and missing-value rules. IDs import as strings; dates initially as ISO strings with documented optional derived date variables. Verify supported SPSS limits at implementation; if a text value exceeds them, use a documented key-linked external text companion and report the limitation. Never truncate or claim SPSS import fidelity without an actual import/roundtrip fixture. No `.sav` exporter or statistical aggregation is required for the first implementation.

Optional XLSX uses the same detailed tables/columns, literal string cell types for text, filters, frozen headers, wrapped text, readable widths; no transcript formulas. Keep full canonical table JSONL companions for values Excel cannot represent. An exceptions file identifies table/record/cell and canonical field. Split sheets deterministically when row limits are reached, documenting part names; never truncate at the row/text limits. No assertion that a visually short cell contains only a preview unless labeled.

Per-target validated `Results.jsonl` remains restricted to the exact model assessment fields for that target’s frozen v1 or v2 contract, in canonical order. Separate `Result Index.jsonl` links each line to task/assessment/run/target IDs. Never use a concatenation of wire assessments alone as a cross-run research database. Original model results and selected manual revisions remain distinguishable. The statistical package exports selected assessment provenance; an audit package can additionally include originals/all revisions.

Export freezes selections, metadata values, scope/filter, IDs/order, schema/exporter versions, source/config/request hashes and filenames in a manifest. Later participant-name/affiliation edits cannot change an already-created export. Generation occurs in staging; validate counts/keys/evidence/XLSX agreement, then publish atomically. Exporting missing work requires clear counts in the manifest, not a falsely complete dataset. Preparation/workbook per-target compatibility archives can retain their original five-tab layout; the research package is the broader relational contract.

## 5. Local storage, migrations, recovery

Default new library: `~/Library/Application Support/Syntax/Workspace.syntaxlibrary/`. Settings → Storage can choose another local location, show in Finder, back up, restore, and verify integrity. One active library per app instance, one writer; SQLite WAL, foreign_keys ON, synchronous FULL, busy timeout 5000 ms, all writes through one actor/service. Readers use independent read transactions. No server, cloud account, or network dependency for browsing/exporting saved data. Keep live SQLite out of multiwriter file-sync folders. Opt-in iCloud libraries retain a separate local database on every Mac and synchronize immutable record revisions and verified files through CloudKit; see Documentation/iCloud Libraries.md. Active coding stays on its originating Mac.

Directory contract:

```
Workspace.syntaxlibrary/
  Library.json                    library ID, format/schema version; no credentials
  Research.sqlite                authoritative relational records
  Assets/sha256/ab/<hash>         immutable source/prompt/request/response/manifest bytes
  Runs/<run-id>/                 frozen plan, per-target index and audit material
    Targets/<target-id>/         exact request/result files, manifests and indices
    Attempts/<attempt-id>/       stdout events, stderr, final, runtime/tmp/logs
    Smoke Tests/<attempt-id>/    synthetic requests/finals/events and usage
  Coding Work/empty/             constant empty coder working directory; no state
  Staging/                       incomplete imports/exports/assets; recovery journal
  Backups/<timestamp-id>/        complete verified backup snapshots
```

Relative references and asset hashes make a library portable. Original absolute paths are provenance only. Authoritative transcript/codebook/assessment content is in SQLite plus immutable managed assets; external folders are not required after a successful import. Settings/preferences use UserDefaults; directory access bookmarks use platform storage; CLI owns its credentials. No secrets in manifests, logs, library bundles, or exports.

Asset commit: write a unique staging file, flush, hash/verify, atomically move to its content-addressed location, then commit the referencing DB transaction. Reusing a hash requires verifying existing bytes. Crash before DB commit leaves a harmless unreferenced asset; crash after commit cannot leave a reference to an unwritten asset. Reconcile staging on launch. Persist raw response/events before assessment validation/commit. Atomic status transitions and the durable event sequence drive UI and exported logs; JSON progress files are derived projections, never competing writers.

Backup is a complete library snapshot: pause dispatch, drain active attempts, close/checkpoint writer activity as needed; use SQLite backup API for a consistent database plus all referenced assets/run artifacts, manifest/checksums and schema/engine versions. Verify it before marking complete. Never copy only the main SQLite file while WAL is active. Retain 7 daily + 4 weekly automatic snapshots plus explicit manual backups; do not delete the only verified backup. Automatic backups before migration and once daily when changed; surface failures in Settings. Backups inside the library do not protect against disk loss; Settings supports an external destination.

Restore into a new library directory; verify database integrity/foreign keys, assets/hashes, versions and frozen successful responses before opening it. Never overwrite the active library directly. Move library only while idle, copy/verify/switch atomically, retain old location until confirmed. Interrupted attempts recover through the execution contract, not SQLite guessing.

Migrations are numbered, transactional where supported, backed up and verified. A newer schema opened by an older app gives a clear incompatibility error, not an automatic downgrade. The reference schema is for an isolated new library; adopting an existing Syntax library requires a dedicated, tested migration preserving all IDs/assets/results/settings. No automatic destruction, reset, or silent merge of the current app's data. Source/package folder `/syntax-coding` contains code/specs, not the user's live research database.

## Worked examples and acceptance cases

1. **One participant, several sessions.** Person P1 belongs to project A and has sessions S1/S2/S3 with a guide. Each has one transcript/preparation. LOC and AGY are selected for all three: 6 run targets. If each has four focal blocks, that is 24 independent model tasks, not six model conversations. Research identity stays P1; session sequence/type/date remain separate. A new employer affiliation does not rewrite earlier session dates or duplicate assessments.
2. **Batch spanning participants.** Add P2/S4; select its two dimensions in the same project A run: 8 targets/32 tasks. Shared concurrency 16 means at most 16 active processes over the entire batch, including retries. S1 may be Coaching while S4 is Follow-up. One person can also belong to project B with a separate project code and result selections.
3. **Rerun with changed settings.** Repeat S1 LOC with low rather than high reasoning: new configuration/run/target, same preparation/blocks; four new tasks/assessment IDs. Old high results remain selected unless explicitly switched. Switching uses the entire low target, exposing its failures without borrowing high results. Changing a sentence later creates a source/preparation revision, retaining both runs.
4. **Experiment comparing conditions.** Freeze S1/S2 preparations and LOC; high/concurrency8 vs low/concurrency16, two repetitions each. Four separate condition-runs × two transcript targets × four focal blocks = 32 tasks. Each condition records its own configuration/concurrency and fresh sessions; same prepared source and codebook are reused by reference, never previous assessments. Results stay in Experiment Bench; ordinary selected results are unchanged. Throughput/tokens/failures and optional paired code/evidence agreement refer to matched focal identities, never a claim of accuracy or a selected winner.

`verify_contract.py` mechanically checks the reference schema and these example counts/relationships, repeated codes with different evidence, unique task/session identity, absence of failure outcomes, whole-target result selection, Unicode span recovery, and export contract consistency. This is contract verification, not application end-to-end verification.

## Development entry criteria and remaining verification

This specifies product behavior; no new design workshop is required. Implement the database/import/prepare/run/results/export path first, then expand batch/dimensions/manual coding/experiments using the same contracts. Before production execution, prove the version-specific CLI isolation/settings/concurrency profile with synthetic data. Before declaring exports reliable, execute real XLSX/SPSS roundtrip fixtures and interruption/restore tests. These are engineering acceptance checks, not unresolved user preferences.

The following are explicitly **not yet verified by this specification**: live model access/inference, N-way safe execution, effective tier/snapshot availability, actual CLI runtime-state isolation, end-to-end current Verbatim fixture import, production migration, native app implementation, and statistical software roundtrips. They must not be described as completed development.

## Sources inspected

Verbatim source: `Sources/TranscriptCore/Models.swift`, `Export.swift`, `FolioCompatibility.swift`, `TranscriptStructure.swift`; `Sources/Verbatim/Services/ProjectRepository.swift`. Preparation source: `preprocessing-app/engine/prepare_transcript.py`, `sentences.py`, `segmentation.json`. Absolute paths/hashes are recorded in `Source Verification.json`.

Official sources checked 16 October 2026:
- [Non-interactive execution, schema and authentication](https://learn.chatgpt.com/docs/non-interactive-mode)
- [App-server account, login and model surfaces](https://learn.chatgpt.com/docs/app-server)
- [CLI options](https://learn.chatgpt.com/docs/cli/reference)
- [Configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)

The documented CLI/app-server capabilities establish the supported integration direction; local tests must establish actual behavior for the selected installed binary/account. No separately billed API requests were made.


## Research records update (0.2.0)

Person and organization editors save identity, newly drafted counterparts, dated affiliations, memberships, and typed research values in one transaction. Cancel discards unsaved drafts. Existing relationships retain stable IDs when roles, dates, codes, cohorts, job titles, departments, notes, and research values are edited. To link a different person or organization, create an additional relationship. Organization type/industry/location are optional descriptive fields; employer/sponsor/research partner remain relationship roles.

Library schema 2 is an additive migration from schema 1. Existing libraries receive a verified complete backup under Backups/Before-research-schema-2-* before migration. Engine/schema.sql is the schema-1 bootstrap; Engine/research_schema.sql is the schema-2 migration. Documentation/Contract/schema.sql represents the resulting reference schema.

Export contract 1.1 adds research notes, organization details, stable project-person relationship IDs, ResearchFields, ResearchValues, and ResearchChoices. Numeric values have a numeric column; dates, text, and single choices have their own columns; canonical value_json retains the complete value. Multiple selections also have one ResearchChoices row per selected option. These are recorded data, not aggregates. Research-only packages can be exported library-wide or for a project before coding exists; coding packages include the applicable fields alongside their existing referenced metadata. Each export freezes metadata and never updates an earlier export.

### Person roles (0.11.0)

`people.role` is the current directory classification, restricted to `participant` or `guide`. It is available on creation, linked-person creation, full edit and directly in the person detail pane. Project membership no longer exposes an editable person-role field. Organization/project and affiliation roles keep their separate meanings. Directory roles and import person choices use the current person field; an existing selected source link remains available when revisiting a historical import. Changing a speaker role explicitly clears an incompatible person choice. Changing a person role does not rewrite project memberships, session membership, frozen speakers, prepared text, assessments or requests.

Library schema 5 adds this field with a verified pre-migration backup. A single recognized historical role is carried forward; conflicting or absent roles remain null and show Choose role. New person forms default to Participant and permit only Participant/Guide. Existing project role values and stable membership IDs are preserved. Export contract 1.4 adds nullable People.role; historical SessionPeople.role and Speakers.role retain their original meanings.

Replication emits schema-5 packets. Upgraded clients accept schema-4 history, normalize its absent person role only in memory, and retain original packet bytes/hashes. Earlier clients do not accept schema-5 packets; update every Mac sharing a library before editing it with 0.11.0. CloudKit record types and production container schema are unchanged. Release preparation must use --shared-library-change and verify a second-Mac pilot before marking this release complete.


### Request contract v2 (0.12.0)

LOC-0.3-P2 changes input/output transport instructions while preserving the complete embedded LOC-0.3 codebook. Existing saved prompt versions are never rewritten. Codebook Studio flags legacy prompts and offers an explicit bundled LOC update review; publishing creates a prompt version under the existing dimension/codebook when its codes match. Custom prompts require an explicit new version with the v2 header and output specification. Saved configurations remain inspectable; old prompt selections cannot start a new model run. Manual coding remains available.

V2 wire Results.jsonl contains only the four assessment fields. The local Result Index.jsonl carries transcript/block/task/assessment/run linkage and contract identity; research exports retain relational IDs and evidence as before. Raw responses are preserved separately, without adding local linkage to the model-returned object.

Recovery derives the response contract from each immutable prompt schema. Legacy continuation verifies original engine snapshot hashes, master/schema hashes, request bytes, security profile and pinned CLI; it records current compatibility engine hashes separately, preserving the original condition hashes. Existing successful assessments are revalidated without recoding. Changes to a frozen current engine condition continue to block resumption. This update does not change database schema 5 or CloudKit record format 1; connected Macs must use compatible app versions to validate newly synchronized v2 results.
