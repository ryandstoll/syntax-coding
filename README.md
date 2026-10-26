# Syntax

Syntax is a native macOS application for qualitative coding, built for a small research team working with multiple participants, sessions and coding dimensions.

Import transcripts, organize research records, apply versioned dimensional codebooks, inspect coding alongside its supporting language, and export a detailed dataset for statistical analysis. Syntax provides coding and processing descriptives; statistical analysis takes place in your chosen analysis software.

## Getting started

The current release requires an Apple Silicon Mac running macOS 14 or later. Automated coding uses your ChatGPT sign-in through the official local Codex CLI. Configure the connection in **Settings → Connection & models**. Model availability depends on the connected account.

1. **Open or create a library.** A library contains its own projects, research records, transcripts, codebooks and coding history.
2. **Import one or more transcripts.** Import from Verbatim or a supported transcript export or prepared folder. Confirm the project, participant and guide identities, speaker mappings, and each transcript’s session details. Transcript preparation happens within Syntax.
3. **Choose dimensional codebooks.** Select a published codebook and prompt version for each dimension you want to apply.
4. **Configure and start coding.** Choose the model, reasoning effort, context window and concurrency, or apply a saved configuration. Start or queue the run.
5. **Inspect the results.** Browse assessments and assignments, read their exact supporting language, and view descriptives and processing information.
6. **Export the dataset.** Export the selected results and linked research records for use in SPSS, Excel or another analysis environment.

## Working in Syntax

| Area | Purpose |
|---|---|
| **Coding Results** | Browse assessments, assignments, supporting evidence, conversational context and descriptives. Make optional coding revisions, notes or flags. |
| **Transcripts** | View source transcripts, prepared response blocks and sentences, with their revision history. |
| **Runs** | Inspect execution settings, progress, failures, request history, timing, token usage and estimated API costs. |
| **Queue** | Manage queued coding work on this Mac. |
| **Codebook Studio** | Create dimensions, author or import codebooks and master prompts, save drafts, publish versions, duplicate dimensions and restore earlier content as a new version. |
| **Experiment Bench** | Compare coding conditions using different models, reasoning settings, codebook versions, context windows or concurrency, with independent repetitions. |
| **People & organizations** | Choose Participant or Guide directly on each person; maintain profiles, organizations, dated affiliations and project memberships. |
| **Projects** | Organize research records, sessions and transcripts, including project-specific research fields. |

Projects can involve multiple organizations, and people can participate in multiple projects. Persistent identities connect a participant’s sessions and transcripts across time.

**Settings → Configurations** stores reusable combinations of codebooks and execution settings. Changes create new configuration versions; existing runs keep the settings with which they were created.

## Importing text transcripts

Import speaker-labeled `.txt` or `.md` files directly, including transcripts cleaned outside Verbatim. Syntax accepts common timestamped headings and `Speaker: speech` layouts. Indentation around an optional metadata header and ordinary blank-line differences do not block import.

Review the detected speakers and turn preview, map participant speakers to people, and confirm the preview before preparing. For names on separate lines without timestamps, enter the speaker labels in Text format and recheck. Every parsed turn is available in the preview with source line numbers. A problem identifies its file, line and corrective action. In a batch, files needing attention stay available for retry while ready files can import separately.

## Understanding coding results

An **assessment** evaluates one focal response block for one dimension. It records one of three outcomes: **Codes Assigned**, **No Applicable Code** or **Insufficient Evidence**.

An **assignment** applies one code to a supporting passage within that focal response. An assessment can contain several assignments, including the same code applied to different passages.

For example, 72 assessments might include 30 assessments with codes and 62 total assignments. These measure different things: responses evaluated, responses receiving codes, and individual code applications.

Assignments link directly to the prepared source sentences. Optional manual revisions retain the original model assessment and its history. Human approval of every assignment is not required.

## Coding execution and provenance

Each automated coding request independently evaluates one focal response for one dimension using its configured context. Concurrency is shared across the transcripts and dimensions within a run; its configuration has no fixed upper cap.

Syntax preserves complete requests, original responses, attempt history, execution settings and available usage measurements. Mechanical validation checks the response structure, identifiers, code IDs and supporting sentence references. A failed request or invalid response remains a failure rather than becoming a coding outcome.

Source transcripts, preparations, published codebooks and prompts retain their versions. Reruns preserve earlier results, and result selection determines which coding is used in ordinary results views and exports. Experiment results remain separate until explicitly selected.

When coding runs, the coding instructions and focal/context transcript text are sent to the model service. Saved libraries remain available for browsing and export offline. Estimated API costs are model-specific comparisons based on published rates and reported usage; they are not a separate ChatGPT bill.

## Libraries, sharing and recovery

Libraries are stored locally as `.syntaxlibrary` folders containing a SQLite database and managed source and run files. Manage libraries from the sidebar selector or **Settings → Storage**.

Optional iCloud connection supports personal libraries and invited shared libraries, with a local copy on each connected Mac. **Sharing gives access to the entire library**, including its projects and retained history. Read-only invitations are supported.

A coding run executes and is controlled on the Mac that starts it. Other connected Macs can browse synchronized progress and saved results. Account credentials, active execution state and device-specific destinations stay on their originating Mac.

Syntax provides automatic and manual verified backups, external backup destinations, integrity checks and restoration into a separate library. Sync and backups serve different purposes; keep an independent backup to protect against loss of the original storage.

## Exports

Coding exports contain detailed linked records: assessments, assignments, sentence evidence, task status, research metadata and run/codebook/configuration provenance. Packages support CSV, canonical JSONL and Excel, with a data dictionary, export manifest and generated SPSS import syntax. Research records can also be exported before coding.

Exports preserve the selected scope and source values. Values exceeding a format’s limits are retained in canonical companion files with an exceptions report. Export packages do not require frequency tables or derived participant scores.

An actual import and roundtrip in installed SPSS remains unverified. Automatic response validation establishes structural integrity and valid evidence references; it does not establish the substantive correctness of coding.

## Updates

Production releases are Developer ID signed, Apple notarized and delivered through Syntax’s private Sparkle updater. Update access is configured in **Settings → General**. Before installation, Syntax verifies a recovery backup and protects unfinished coding work.

Installed release at the time of this update: **0.9.0, build 19**. The source candidate is specified by `Release.json`.

## Development

The application uses SwiftUI and AppKit, a local Python processing engine, and the Eighth Clime design system shared with Verbatim. SwiftPM pins Sparkle in `Package.resolved`; the update service pins its dependencies in `UpdateService/package-lock.json`.

For a fresh checkout, use an Apple Silicon Mac with Xcode providing Swift 6 and Python 3.9 or later available as `python3`. Restore the local processing runtime from a signed Syntax release whose embedded runtime manifest matches this checkout:

```sh
python3 script/bootstrap_runtime.py --from-app /Applications/Syntax.app
python3 script/bootstrap_runtime.py --check
git config --local core.hooksPath .githooks
```

The bootstrap verifies the app signature, developer team, Python version and all 43 pinned package versions before restoring `Runtime/`. It makes no downloads, reads no library or account credentials, and never replaces an existing runtime. The team’s signed app supplies the runtime; a source checkout alone does not include those binaries. Use `--check` when `Runtime/` is already present.

Build and run the source checks (adjust the Xcode path if installed elsewhere):

```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
swift build
./script/test.sh
./script/test_desktop.sh
./script/test_library_catalog.sh
./script/test_model_choices.sh
python3 script/check_repository.py
python3 -m unittest discover -s Tests/Repository -v
```

The test suite generates synthetic data under the ignored `Verification/` directory. It does not need an existing research library or make participant model requests. With Node.js 22 or later and npm installed, test the private update service using `npm --prefix UpdateService ci` followed by `npm --prefix UpdateService test`.

`./script/build_and_run.sh` builds and opens **Syntax Development**, with its own fictional libraries, preferences and credentials. Coding is simulated by default; installed Syntax can remain open. See [Development](Documentation/Development.md) for real-coding opt-in and reset behavior.

Use the [repeatable release workflow](Documentation/Release%20workflow.md) for signed production distribution. Development packaging and signed production distribution are separate workflows. Packaging also requires the restored runtime and SwiftPM-resolved Sparkle resources. Keep provisioning profiles and private signing/deployment configuration local; example configurations are included under `Signing/` and `UpdateService/`. Apple and Sparkle signing keys remain in the Mac’s Keychain.

No participant data is needed for development tests. `--verification-library` selects a separate QA workspace for the exact production candidate, with isolated preferences and simulated coding.

| Location | Contents |
|---|---|
| `Sources/Syntax/` | Native application, state and process bridge |
| `Sources/EighthClimeDesign/` | Shared design components and resources |
| `Engine/` | Research storage, import, preparation, coding, validation and export |
| `Tests/` | Engine and desktop regression checks |
| `Runtime/` | Local processing dependencies, restored separately and excluded from Git |
| `UpdateService/` | Private update service |
| `Documentation/` | Architecture, contracts and implementation notes |
| `Verification/` | Local test and release verification records, excluded from Git |

Further documentation:

- [Architecture](Documentation/Architecture.md)
- [Implementation contract](Documentation/Contract/Implementation%20Contract.md)
- [Export contract](Documentation/Contract/Export%20Contract.json)
- [iCloud libraries](Documentation/iCloud%20Libraries.md)
- [Cost estimates](Documentation/API-Equivalent%20Pricing.md)

## Repository boundaries

Commit application and engine source, synthetic fixtures, design resources, dependency lockfiles, documentation and reusable development scripts. Research libraries, imports/exports, runtime binaries, builds, local verification history, activation codes, provisioning profiles and private configuration stay on the local Mac and are excluded by `.gitignore`.

`python3 script/check_repository.py` checks the current commit candidates. The included pre-commit hook checks the **staged file contents**, including files explicitly added despite ignore rules. It blocks excluded paths, known credential patterns, machine-specific home paths and files larger than 10 MiB. This is a targeted guard; review newly added data before committing.

Local release verification reports and the historical README remain in the ignored local folders. They are not required for a fresh source checkout. Existing one-off release-audit scripts refer to those historical local artifacts; they are separate from the reusable source test suite.

The source repository does not include Apple signing credentials, Sparkle private keys or update-service access credentials.


New model runs use the `syntax-assessment-v2` request/response format: research identifiers remain in Syntax, while the model receives focal text, sentence labels, roles and configured context. Source speech is preserved, including names within it. Select a compatible prompt (bundled LOC-0.3-P2, or a new custom prompt version); Codebook Studio identifies older formats. Existing runs retain their frozen v1 contract. Research exports keep their linked identities; wire Results.jsonl and its local Result Index.jsonl are separate. See [Implementation Contract](Documentation/Contract/Implementation%20Contract.md#request-contract-v2-0120).
