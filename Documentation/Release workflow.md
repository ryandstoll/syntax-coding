# Repeatable Syntax releases

`python3 script/release.py` is the release entry point on the release Mac.
It coordinates the existing packaging, Apple, DMG and Sparkle tools. It never
replaces installed Syntax during preparation, changes libraries, issues codes,
deploys a Worker, or changes access permissions.

Stages are separate: prepare → native QA → Apple acceptance → signed update →
published → installation verified. **Published does not mean complete.**

## One-time setup

```sh
python3 script/release.py setup
python3 script/release.py doctor --online
```

Setup installs pinned release-only packages in `.build/release-tools`. Subsequent
commands use that environment automatically. These dependencies are not shipped
in Syntax. The online doctor only reads: Apple authentication, signed R2 feed,
private delivery and unauthenticated rejection. It does not prove write access.

Prerequisites:

- Existing Developer ID identity and Production profile selected by ignored
  `Signing/Cloud Production.private.json` and identity from `Signing/Distribution.json`.
- Apple credentials stored by `notarytool store-credentials` under profile
  **Syntax Notarization**, or select an existing verified profile using ignored
  `Release/Credentials.private.json` (see the example file). Apple-team credentials
  may be reused across these apps without copying their password.
- A **login** Keychain generic-password item named/service
  **Syntax R2 Release Uploader**. Account is the Access Key ID; password is
  the Secret Access Key. Grant Object Read & Write only for `ecl-syntax-updates`.
  iCloud Passwords is a separate store and is not read by this CLI.
- Existing Sparkle signing key under account
  `io.eighthclimelabs.syntax.sparkle`, and an already activated release Mac.
  Its device-only update credential is used for private download verification.
- Full Xcode, Python, Node/npm, pinned Swift dependencies and a verified `Runtime/`
  restored using `script/bootstrap_runtime.py`. The coordinator records the runtime
  fingerprint separately because the runtime is intentionally excluded from Git.

`Release/Configuration.json` holds public destinations and credential item names.
Secrets and real provisioning profiles stay local and ignored. Handle macOS
Keychain prompts directly; never put secrets in commands, logs or conversations.

## Prepare committed source

Update **Release.json**, the sole version/build authority for both packagers,
using a new higher build number. Write user-facing HTML notes under
`Release/Notes/` and commit the intended source, version and notes. Do not include
research text or credentials in notes. This tooling change leaves the current
identity at **0.10.0 build 20**; this candidate is not published yet.

```sh
python3 script/release.py prepare --notes 'Release/Notes/VERSION-BUILD.html'
```

Replace the notes placeholder with the actual committed file. Add
`--shared-library-change` when changing shared data, synchronization, schemas or
compatibility; completion then requires a second-Mac pilot.

Preparation independently verifies the current signed feed, rejects reused or
downgraded identities, saves the previous feed/ETag, runs app/tooling and Worker
tests, compiles Release code, verifies the pinned Python runtime,
packages the Production identity, audits the bundle and creates an app-only
notarization archive. It performs no remote writes.

It prints the release folder under `dist/Releases`, dated in America/Phoenix.
For the commands below, replace this quoted placeholder with that folder:

```sh
SYNTAX_RELEASE_DIR='dist/Releases/Syntax-VERSION-BUILD-YYYYMMDD'
```

`Release Record.json` records source commit, completed stages, artifact
fingerprints, Apple ID and receipts. Logs stay local. Do not edit the record to
force a pass or replace reviewed artifacts. A dirty tree or changed source
commit blocks release continuation. Existing manually produced releases are not
automatically migrated.

## Check the actual candidate

```sh
python3 script/release.py qa-launch --release "$SYNTAX_RELEASE_DIR"
```

This opens the exact signed Candidate app with `--verification-library` and
separate QA data, preferences and credentials. Coding is simulated and Production CloudKit is disabled
for that test instance. Installed Syntax can remain open. Use fictional,
disposable fixtures, not a research library. Launch through this command rather
than the ordinary installed app icon.

`Release/QA Checklist.json` records baseline behavior alongside approved design
guidance in the shared `Sources/EighthClimeDesign` components: appearance, library/sidebar, Settings,
transcript import/preparation, multiple dimensions/sessions, queue/progress,
results/evidence/exports, codebooks/configurations/experiments, storage and updates.
Add specific scenarios when needed. No participant transcripts or real model requests are needed for ordinary QA.

Copy `QA Evidence.template.json` to an evidence file. Record reviewer, date,
observations and screenshot locations; keep its source/candidate fingerprints.
Only mark checks PASS after performing them. An agent may record checks it
actually performed; this does not introduce another design-approval request.

```sh
python3 script/release.py qa --release "$SYNTAX_RELEASE_DIR" --evidence '/absolute/path/QA Evidence.json'
```

Incomplete evidence and modified candidates cannot pass.

## Apple submission and local staging

Run notarization only once the exact upload is authorized:

```sh
python3 script/release.py notarize --release "$SYNTAX_RELEASE_DIR"
python3 script/release.py resume --release "$SYNTAX_RELEASE_DIR"
```

Submission intent is saved before upload. Apple's ID/receipt are recorded and
processing is checked without indefinite waits. Once accepted, resume copies the
reviewed app, staples its ticket and checks unchanged payload. Only the outer
`Contents/CodeResources` ticket is excluded; the signed resource manifest is
included. Signature, ticket, Gatekeeper, ZIP integrity and exact extracted contents
are verified. Temporary extracted bundles are removed.

Sparkle's official tool signs a full update ZIP/appcast; both are independently
verified with Ed25519. Delta updates remain disabled. Resume never starts a new
Apple upload or publishes to Cloudflare. If a response was lost, it reconciles
receipt/history. Ambiguous submissions require inspection and the known ID via
`resume --submission-id UUID`; they are never blindly resubmitted. Rejected
builds retain evidence and stop. Fix their cause in a new committed build.

Optional installer:

```sh
python3 script/release.py dmg --release "$SYNTAX_RELEASE_DIR"
```

The existing DMG builder checks the mounted notarized app. The outer DMG is
**signed but not separately notarized**, as its receipt reports; do not describe
it as independently notarized. This command does not publish/upload a DMG.

## Publish the exact signed update

Only run after publication is authorized:

```sh
python3 script/release.py publish --release "$SYNTAX_RELEASE_DIR"
```

The workflow verifies immutable local artifacts, signed feed/ZIP identity,
unchanged live feed/ETag and working activation. It conditionally creates the ZIP
first, reads all its bytes back from R2, checks private HEAD/full/first-and-last
range downloads and unauthenticated HTTP 401, then replaces the feed using
**If-Match** against the saved ETag. Bucket and delivered feed bytes must match.

Existing different ZIPs cannot be overwritten. A changed live feed stops the
operation. After a lost response, retry the explicit publish command: existing
matching bytes are reconciled and verified. Uncertain outcomes stay incomplete.
The adapter has no delete/access-record API and only accepts Syntax feed/ZIP
keys. Old releases, activation records, Worker configuration and ACLs are untouched.

`Previous appcast.xml` retains the previous signed feed. Rollback is manual and
compatibility-aware: restoring an old feed does not downgrade installed apps or
reverse library migrations. Review a recovery or forward fix before acting.

## Verify installation, then finish

Perform a normal Sparkle update on the release Mac. Let active work finish,
install/relaunch, confirm the existing library/unfinished coding protection are preserved,
and check that the updater reports current. Do not replace the app just to make
verification pass. Complete a second-Mac pilot when required.

Fill a copy of `Installation Evidence.template.json` with observed results,
reviewer and time. Keep research text and credentials out of evidence.

```sh
python3 script/release.py finish --release "$SYNTAX_RELEASE_DIR" --evidence '/absolute/path/Installation Evidence.json'
```

The installed app must match the notarized fingerprint and pass trust checks.
Evidence of the real install/library checks and any required second-Mac pilot
is mandatory. Publication alone cannot finish a release.

## Resume and retention

```sh
python3 script/release.py status --release "$SYNTAX_RELEASE_DIR"
python3 script/release.py resume --release "$SYNTAX_RELEASE_DIR"
python3 script/release.py compact --release "$SYNTAX_RELEASE_DIR"
```

Status verifies retained artifacts and distinguishes Published from Complete.
Resume keeps passed stages and reconciles stage-boundary interruptions. Unsealed
partial builds can be recreated; sealed artifacts cannot be replaced. Concurrent
release commands are locked out. Do not reuse abandoned build numbers.

Compact is explicit and requires verified completion. It removes only that
release's generated candidate, submission archive and redundant notarized copies.
Signed download ZIP, signed current/previous feeds, optional DMG, notes, evidence,
checksums and receipts remain. Retired fingerprints remain in the record.
Interrupted compaction is resumable. `.build`, installed apps, libraries and
other release folders are never cleaned by this command.

## Validation

```sh
.build/release-tools/bin/python -m unittest discover -s Tests/Tooling -p 'test_*.py'
bash script/test.sh
cd UpdateService
npm test
```

Workflow tests use fictional bundles/in-memory services, botocore Stubber and
temporary in-memory signing keys. They cover interruption, lost responses,
stale-feed races, artifact changes, QA/installation gates, Apple rejection,
conditional writes, private ranges, secret redaction and compaction. No automated
test publishes a release. The online doctor is a separate read-only live check.
The first real release through this coordinator remains an integration check;
simulated services do not prove that a new live upload/install occurred.

References: [R2 S3 compatibility](https://developers.cloudflare.com/r2/api/s3/api/),
[Apple notarization](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow),
[Sparkle publishing](https://sparkle-project.org/documentation/publishing/).

## Enter the uploader credential locally

Create an R2 **Object Read & Write** token scoped only to `ecl-syntax-updates`.
Open `script/setup_release_credentials.command` in Terminal, then enter its Access
Key ID and Secret Access Key at the hidden prompts. The helper writes directly to
the login Keychain using Security.framework; values never enter shell arguments,
source files or logs. An existing item is preserved rather than overwritten.
Handle any Keychain access dialog yourself. After setup, run `doctor --online`
for read-only Apple/feed/download checks; this does not publish or prove write access.
