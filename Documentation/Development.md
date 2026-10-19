# Syntax development

Run `./script/build_and_run.sh` to build and launch `dist/Syntax Development.app`.
Installed Syntax can remain open. Quit Development normally before rebuilding.
`--build-only`, `--verify`, `--debug`, `--logs`, `--telemetry` are available.
Use the existing runtime bootstrap instructions in the README for a fresh checkout.

Development uses bundle identifier `io.pathways.syntax.development`, executable
`SyntaxDevelopment`, `~/Library/Application Support/Syntax Development`, a separate
preferences domain/device identity and separate update credential namespace.
Nothing is migrated from production. A visible banner identifies the environment.

The first simulated launch creates fictional participants Alex and Sam, guide
Morgan, four sessions, two example dimensions, a batch and an experiment. Later
launches preserve edits. These dimensions and deterministic outputs are interface
fixtures, not validated scientific coding instruments. Simulation uses the real
preparation, scheduling, validation, persistence and export pipeline. Token usage
is unavailable, never invented. Frozen plans and export manifests identify simulation.
The banner's Simulation menu selects Normal, Slow, Request Failure or Invalid
Response. Failures affect the first focal task of subsequent attempts. Pause/drain
and resume work through the ordinary controls.

Development cannot connect to production iCloud, accept production shares,
activate private updates or register as the transcript-handoff handler. Libraries
must stay within its workspace. Explicit import/export of disposable test copies is
supported; known production paths, external libraries and external directory links
are rejected before engine operations. These are application guardrails, not an OS
sandbox. Do not select real participant material for development.

`./script/build_and_run.sh --reset-data` clears only marked fictional libraries
and retains development credentials/preferences. Unknown content, links and
unmarked libraries make reset stop without deleting them. No production data is reset.

## Optional real coding

Use `SYNTAX_REAL_CODING=1 ./script/build_and_run.sh` only for an intentional service
integration check with disposable inputs. The banner identifies real coding.
Sign in explicitly from the development Connection settings. Credentials are never
copied from normal Syntax or Codex. The engine overrides `CODEX_HOME` to its own
`Codex` directory and explicitly selects file credential storage for both account
RPC and each fresh coding invocation. The directory has owner-only permissions.
No separately billed API mechanism is introduced. [Official authentication
reference](https://learn.chatgpt.com/docs/auth) documents credential storage.

Before using that mode, run `python3 script/verify_development_connection.py`.
It checks that a clean disposable Codex home has no signed-in account. It performs
no login or model request and writes only a boolean verification report. Actual
real-coding/sign-in remains a separate integration check; simulated tests do not
prove model service behavior.

## QA and tests

`bash script/test_all.sh` runs the engine, native checks, repository checks and
release-tooling tests. Install pinned tooling once with `python3 script/release.py
setup`. Test libraries are disposable. Ordinary builds have no cloud entitlements.
The release coordinator's `qa-launch` opens the exact signed production Candidate
with `--verification-library` inside its release folder; this isolates preferences,
credentials and data, disables cloud/updates, and simulates coding. Cloud integration
requires a separately provisioned Development-environment host and disposable
libraries; production-candidate simulation does not prove live cloud behavior.

Exact-candidate QA retains the Production bundle identity to test the shipped app.
Application-managed preferences are isolated; macOS can still record presentation
metadata for that bundle. Routine Syntax Development uses a separate bundle identity.
