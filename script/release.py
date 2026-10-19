#!/usr/bin/env python3
"""Resumable local releases. Only notarize and publish perform remote writes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import uuid
from zoneinfo import ZoneInfo

from release_support import (ROOT, Record, ReleaseError, Runner, atomic_json, audit_bundle,
                             feed_item, git_output, now, read_json, release_lock, sha256,
                             source_commit, tree_hash, version)
from release_transport import Delivery, FEED_KEY, ORIGIN, R2, RemoteFeed, delivery_token


def config(root):
    value = read_json(root / "Release/Configuration.json")
    private = root / "Release/Credentials.private.json"
    if private.exists():
        override = read_json(private)
        if set(override) != {"apple_profile"} or not isinstance(override["apple_profile"],str) or not override["apple_profile"].strip():
            raise ReleaseError("Credential overrides may only select an existing Apple notarization profile.")
        value.update(override)
    # This workflow is intentionally limited to the established Syntax service.
    if (value.get("format") != 1 or value.get("r2_bucket") != "ecl-syntax-updates" or
            value.get("r2_account_id") != "34e19b33e79ab1cf2d27413482dccc89"):
        raise ReleaseError("Unexpected release service. Review configuration before changing destinations.")
    return value


class Workflow:
    def __init__(self, root=ROOT, record=None, runner=None, remote=None, delivery=None):
        self.root, self.record = Path(root).resolve(), record
        self.runner = runner or Runner(record, self.root)
        self.settings = config(self.root)
        self.updates = read_json(self.root / "Resources/Update Configuration.json")
        if self.updates["feed_url"] != ORIGIN + "/" + FEED_KEY:
            raise ReleaseError("Unexpected private update feed.")
        self._remote, self._delivery = remote, delivery

    @property
    def remote(self):
        if self._remote is None:
            self._remote = R2.connect(self.settings)
        return self._remote

    @property
    def delivery(self):
        if self._delivery is None:
            self._delivery = Delivery(delivery_token(self.settings))
        return self._delivery

    def script(self, name, *arguments):
        self.runner.run(name.removesuffix(".py"), [sys.executable, self.root / "script" / name, *arguments])

    def verify_feed(self, path):
        self.runner.run("Verify signed feed", ["node", self.root / "script/verify_sparkle.mjs",
                                               self.updates["public_ed_key"], path])
        return feed_item(Path(path).read_bytes())

    def validate_source(self):
        source_commit(self.root, self.record.data["source_commit"])
        if version(self.root) != self.record.data["release"]:
            raise ReleaseError("The tracked version changed after this release was started.")

    def guard(self):
        self.validate_source()
        self.record.verify()
        if self.record.data.get("runtime_sha256") and tree_hash(self.root / "Runtime") != self.record.data["runtime_sha256"]:
            raise ReleaseError("Pinned runtime bytes changed after preparation.")

    def fresh_directory(self, name):
        path = self.record.inside(name)
        # Only incomplete generated stage output in this marked release can be
        # replaced. Completed artifacts have already been sealed and checked.
        if path.exists():
            if path.is_symlink():
                raise ReleaseError("Generated stage output must not be a symlink.")
            shutil.rmtree(path)
        path.mkdir(parents=True)
        return path

    def prepare(self, notes, date, shared_library_change=False):
        commit = source_commit(self.root)
        release = version(self.root)
        notes = Path(notes).resolve()
        if not notes.is_relative_to(self.root) or notes.suffix.lower() != ".html":
            raise ReleaseError("Use a committed HTML release-notes file inside this repository.")
        try:
            git_output(self.root, "ls-files", "--error-unmatch", str(notes.relative_to(self.root)))
        except subprocess.CalledProcessError:
            raise ReleaseError("Commit the release notes before preparing the release.") from None
        if not re.fullmatch(r"\d{8}", date):
            raise ReleaseError("Release date must use YYYYMMDD.")
        datetime.strptime(date, "%Y%m%d")
        releases = self.root / "dist/Releases"
        if list(releases.glob(f"Syntax-*-{release['build']}-*")):
            raise ReleaseError("This build number already has local release artifacts. Resume it or use a new build number.")
        current = self.remote.feed()
        # Verify the current signed feed before treating its identity as trusted.
        check = self.root / "Verification/Release Workflow/Current appcast.xml"
        check.parent.mkdir(parents=True, exist_ok=True); check.write_bytes(current.data)
        published = self.verify_feed(check)
        if (release["build"] <= published["build"] or
                tuple(map(int, release["version"].split("."))) < tuple(map(int, published["version"].split(".")))):
            raise ReleaseError("Increase Release.json's build number; do not reuse or downgrade a published release.")
        key = f"syntax/releases/Syntax-{release['version']}-{release['build']}.zip"
        if self.remote.head(key) is not None:
            raise ReleaseError("This release ZIP already exists remotely. Use a new build number.")
        directory = releases / f"Syntax-{release['version']}-{release['build']}-{date}"
        self.record = Record.create(directory, {"source_commit": commit, "release": release, "date": date,
                                               "shared_library_change": shared_library_change, "runtime_sha256": tree_hash(self.root / "Runtime"),
                                               "previous_feed_etag": current.etag, "archive_key": key}, initial_files={
                                                   "previous_feed": ("Previous appcast.xml", current.data),
                                                   "notes": ("Release notes.html", notes.read_bytes()),
                                                   "checklist": ("QA Checklist.json", (self.root / "Release/QA Checklist.json").read_bytes())})
        self.runner.record = self.record
        print("Release folder: " + str(directory), flush=True)
        self.record.done("initialized")
        self.prepare_local()

    def prepare_local(self):
        self.guard()
        # Reconcile a crash after artifacts were atomically sealed but before
        # the following stage marker was saved. Never rebuild those artifacts.
        if "candidate" in self.record.data["artifacts"] and not self.record.has("candidate"):
            app = self.record.artifact("candidate")
            self.record.data["candidate_payload_sha256"] = tree_hash(app, without_ticket=True)
            self.record.done("candidate")
        if {"distribution", "submission_zip"} <= self.record.data["artifacts"].keys() and not self.record.has("archive"):
            self.record.done("archive")
        if not self.record.has("tests"):
            self.runner.run("App and tooling tests", ["bash", "script/test_all.sh"])
            self.runner.run("Pinned update-service dependencies", ["npm", "ci"], cwd=self.root / "UpdateService")
            self.runner.run("Update-service tests", ["npm", "test"], cwd=self.root / "UpdateService")
            self.validate_source()
            self.record.done("tests")
        if not self.record.has("candidate"):
            flags = ["--cache-path", self.root / ".build/cache", "--config-path", self.root / ".build/config",
                     "--security-path", self.root / ".build/security"]
            self.runner.run("Release compilation", ["swift", "build", "-c", "release", *flags])
            binary_dir = self.runner.capture(["swift", "build", "-c", "release", *flags, "--show-bin-path"]).strip()
            self.script("bootstrap_runtime.py", "--check")
            directory = self.fresh_directory("Candidate")
            app = directory / "Syntax.app"
            self.script("package_app.py", "--environment", "production", "--binary", Path(binary_dir) / "Syntax",
                        "--output", app, "--identity", read_json(self.root / self.settings["identity_config"])["signing_identity"],
                        "--cloud-config", self.root / self.settings["signing_config"])
            info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
            if (info["CFBundleShortVersionString"] != self.record.data["release"]["version"] or
                    info["CFBundleVersion"] != str(self.record.data["release"]["build"])):
                raise ReleaseError("Packaged app identity differs from Release.json.")
            audit_bundle(app)
            self.validate_source()
            self.record.seal("candidate", app)
            self.record.data["candidate_payload_sha256"] = tree_hash(app, without_ticket=True)
            self.record.done("candidate")
        if not self.record.has("archive"):
            directory = self.fresh_directory("Distribution")
            self.script("prepare_distribution.py", "--app", self.record.artifact("candidate"),
                        "--output", directory)
            report = read_json(directory / "Distribution Preparation.json")
            archive = Path(report["submission_zip"])
            self.record.seal_many({"submission_zip": archive, "distribution": directory})
            self.record.done("archive")
        self.qa_template()
        print("Prepared. Review the exact Candidate app; record the completed QA evidence before notarization.")

    def qa_template(self):
        path = self.record.directory / "QA Evidence.template.json"
        if path.exists():
            return
        checks = read_json(self.record.artifact("checklist"))
        atomic_json(path, {"source_commit": self.record.data["source_commit"],
                           "candidate_sha256": self.record.data["artifacts"]["candidate"]["sha256"],
                           "reviewer": "", "reviewed_at": "", "checks": {check["id"]: "NOT RUN" for check in checks},
                           "notes": "Describe changed-behavior scenarios, screenshots and any limits."})

    def qa(self, evidence):
        self.guard()
        if not self.record.has("archive"):
            raise ReleaseError("Prepare the complete release candidate first.")
        value = read_json(evidence)
        required = {item["id"] for item in read_json(self.record.artifact("checklist"))}
        if (value.get("source_commit") != self.record.data["source_commit"] or
                value.get("candidate_sha256") != self.record.data["artifacts"]["candidate"]["sha256"] or
                not value.get("reviewer", "").strip() or not value.get("reviewed_at", "").strip() or
                any(value.get("checks", {}).get(item) != "PASS" for item in required)):
            raise ReleaseError("QA must name the reviewer, date, source and exact candidate, with every checklist item passing.")
        if self.record.has("qa"):
            if read_json(self.record.artifact("qa_evidence")) != value:
                raise ReleaseError("QA is already recorded. Preserve the existing review evidence.")
            return
        atomic_json(self.record.directory / "QA Evidence.json", value)
        self.record.seal("qa_evidence", self.record.directory / "QA Evidence.json")
        self.record.done("qa")

    def launch_qa(self):
        self.guard()
        app = self.record.artifact("candidate")
        workspace = self.record.directory / "QA Workspace"
        workspace.mkdir(exist_ok=True)
        self.runner.run("Launch isolated candidate", ["/usr/bin/open", "-n", app, "--args", "--verification-library", workspace])
        print("Candidate opened with separate test data, preferences and credentials. Use only disposable fixtures.")

    def notarize(self):
        self.guard()
        if not self.record.has("qa"):
            raise ReleaseError("Complete native QA for this exact candidate before submitting to Apple.")
        if self.record.data.get("apple_submission_started"):
            self.resume_apple()
            return
        archive = self.record.artifact("submission_zip")
        self.record.data["apple_submission_started"] = now()
        self.record.save()  # Persist intent before a potentially uncertain remote outcome.
        receipt = self.record.directory / "Apple Submission.json"
        errors = self.record.directory / "Logs/Apple Submission.log"
        errors.parent.mkdir(exist_ok=True)
        self.record.event("apple_submission_intent")
        print("Submitting the reviewed app-only archive to Apple…", flush=True)
        with receipt.open("w") as output, errors.open("a") as log:
            result = subprocess.run(["xcrun", "notarytool", "submit", str(archive), "--keychain-profile",
                                     self.settings["apple_profile"], "--output-format", "json", "--no-wait"],
                                    cwd=self.root, env=self.runner.env, stdout=output, stderr=log)
            output.flush(); os.fsync(output.fileno())
        if result.returncode:
            raise ReleaseError("Apple submission did not return success. Use resume to reconcile; do not submit again.")
        self.resume_apple()

    def resume_apple(self, submission_id=None):
        if not self.record.has("qa") or not self.record.data.get("apple_submission_started"):
            raise ReleaseError("No reviewed Apple submission is pending. Use notarize for an authorized submission.")
        saved = self.record.data.get("apple_submission_id")
        if submission_id and saved and submission_id != saved:
            raise ReleaseError("The Apple submission ID is already recorded.")
        identifier = saved or submission_id
        receipt = self.record.directory / "Apple Submission.json"
        if not identifier and receipt.exists():
            try:
                identifier = read_json(receipt).get("id")
            except (ValueError, OSError):
                pass
        if not identifier:
            history = json.loads(self.runner.capture(["xcrun", "notarytool", "history", "--keychain-profile",
                                                      self.settings["apple_profile"], "--output-format", "json"]))
            name = self.record.artifact("submission_zip").name
            started = datetime.fromisoformat(self.record.data["apple_submission_started"])
            matches = [entry for entry in history.get("history", []) if entry.get("name") == name and
                       datetime.fromisoformat(entry["createdDate"].replace("Z", "+00:00")) >= started]
            if len(matches) != 1:
                raise ReleaseError("Apple's submission outcome is uncertain. Inspect history and use resume --submission-id UUID; no automatic resubmission occurs.")
            identifier = matches[0]["id"]
        try:
            uuid.UUID(identifier)
        except (ValueError, TypeError):
            raise ReleaseError("Invalid Apple submission ID.") from None
        info = json.loads(self.runner.capture(["xcrun", "notarytool", "info", identifier, "--keychain-profile",
                                               self.settings["apple_profile"], "--output-format", "json"]))
        if info.get("name") != self.record.artifact("submission_zip").name:
            raise ReleaseError("Apple's submission name does not match this release.")
        self.record.data["apple_submission_id"] = identifier
        self.record.data["apple_status"] = info.get("status")
        self.record.save()
        atomic_json(self.record.directory / "Apple Status.json", info)
        if info.get("status") == "Accepted":
            self.record.done("apple_accepted", submission_id=identifier)
            self.stage_update()
        elif info.get("status") in {"Invalid", "Rejected"}:
            self.runner.run("Apple rejection log", ["xcrun", "notarytool", "log", identifier, "--keychain-profile",
                                                   self.settings["apple_profile"], self.record.directory / "Apple Rejection.json"])
            raise ReleaseError("Apple rejected this build. Keep its evidence and fix the cause in a new build.")
        else:
            print("Apple is still processing. Run resume later; no additional archive was submitted.")

    def stage_update(self):
        self.guard()
        if not self.record.has("apple_accepted"):
            raise ReleaseError("Apple must accept the exact candidate first.")
        if {"notarized_app", "notarized_zip", "release_verification"} <= self.record.data["artifacts"].keys() and not self.record.has("notarized"):
            self.record.done("notarized")
        if not self.record.has("notarized"):
            directory = self.fresh_directory("Notarized")
            app = directory / "Syntax.app"
            self.runner.run("Copy accepted candidate", ["/usr/bin/ditto", self.record.artifact("candidate"), app])
            self.runner.run("Staple Apple ticket", ["xcrun", "stapler", "staple", app])
            if tree_hash(app, without_ticket=True) != self.record.data["candidate_payload_sha256"]:
                raise ReleaseError("App payload changed after QA. Only Apple's stapled outer ticket may be added.")
            audit_bundle(app)
            self.script("verify_release.py", "--app", app, "--date", self.record.data["date"], "--no-global-report")
            report = read_json(directory / "Release Verification.json")
            self.record.seal_many({"notarized_app": app, "notarized_zip": Path(report["zip"]),
                                   "release_verification": directory / "Release Verification.json"})
            self.record.done("notarized")
        if {"feed", "update_zip", "publication"} <= self.record.data["artifacts"].keys() and not self.record.has("staged"):
            self.check_staged()
            self.record.done("staged")
        if not self.record.has("staged"):
            output = self.record.directory / "Update Feed"
            if output.exists():
                self.fresh_directory("Update Feed"); output.rmdir()
            self.script("prepare_sparkle_update.py", "--app", self.record.artifact("notarized_app"),
                        "--zip", self.record.artifact("notarized_zip"), "--notes", self.record.artifact("notes"),
                        "--output", output)
            self.record.seal_many({"feed": output / "appcast.xml",
                                   "update_zip": output / self.record.data["archive_key"].rsplit("/", 1)[-1],
                                   "publication": output / "Publication.json"})
            self.check_staged()
            self.record.done("staged")
        print("Signed update is ready locally. Publication requires the separate publish command.")

    def check_staged(self):
        feed = self.record.artifact("feed")
        item = self.verify_feed(feed)
        archive = self.record.artifact("update_zip")
        release = self.record.data["release"]
        if (item["build"] != release["build"] or item["version"] != release["version"] or
                item["url"] != ORIGIN + "/" + self.record.data["archive_key"] or
                item["length"] != archive.stat().st_size or not item["signature"]):
            raise ReleaseError("The staged feed does not identify this exact release ZIP.")
        self.runner.run("Verify signed ZIP", ["node", self.root / "script/verify_sparkle.mjs", self.updates["public_ed_key"],
                                              archive, item["signature"], str(item["length"])])
        return item

    def publish(self):
        self.guard()
        if not self.record.has("staged"):
            raise ReleaseError("Notarize and stage the signed update before publication.")
        if self.record.has("compacted"):
            raise ReleaseError("This completed release has been compacted; it cannot be republished.")
        item = self.check_staged()
        feed = self.record.artifact("feed").read_bytes()
        previous = self.record.artifact("previous_feed").read_bytes()
        current = self.remote.feed()
        # Reconcile a lost PUT response or a crash after feed publication. Only a
        # recorded publication intent permits treating our exact feed as ours.
        already_live = current.data == feed and bool(self.record.data.get("publication_started"))
        if not already_live and (current.data != previous or current.etag != self.record.data["previous_feed_etag"]):
            raise ReleaseError("The live feed changed since preparation. Stop; do not overwrite another release.")
        if feed_item(current.data)["build"] > item["build"]:
            raise ReleaseError("A newer release is live; this feed cannot replace it.")
        # Validate download activation before any write, even if the ZIP exists.
        delivered = self.delivery.feed()
        if delivered != current.data:
            raise ReleaseError("The public update endpoint does not match the current private bucket feed.")
        if not self.record.data.get("publication_started"):
            self.record.data["publication_started"] = now(); self.record.save()
        self.record.event("archive_upload_intent")
        print("Uploading or reconciling the immutable ZIP, then verifying private downloads…", flush=True)
        archive = self.record.artifact("update_zip")
        receipt = self.remote.ensure_archive(self.record.data["archive_key"], archive)
        delivery = self.delivery.archive(item["url"], archive)
        self.record.done("archive_delivered", storage=receipt, delivery=delivery)
        if not already_live:
            # Check local immutable bytes again immediately before the feed PUT.
            self.guard()
            self.record.event("feed_publish_intent")
            print("Publishing the signed feed with the saved ETag…", flush=True)
            self.remote.publish_feed(feed, RemoteFeed(previous, self.record.data["previous_feed_etag"]))
        if self.remote.feed().data != feed or self.delivery.feed() != feed:
            raise ReleaseError("Publication is not yet verified. Resume publish to reconcile; installation is not complete.")
        self.record.done("published", feed_sha256=hashlib.sha256(feed).hexdigest())
        template = self.record.directory / "Installation Evidence.template.json"
        if not template.exists():
            atomic_json(template, {"source_commit": self.record.data["source_commit"], "build": item["build"],
                                   "installed_app_sha256": self.record.data["artifacts"]["notarized_app"]["sha256"],
                                   "reviewer": "", "verified_at": "", "sparkle_install_and_relaunch": "NOT RUN",
                                   "library_preserved": "NOT RUN", "update_reports_current": "NOT RUN",
                                   "mac_b": "NOT RUN" if self.record.data["shared_library_change"] else "NOT REQUIRED",
                                   "notes": "Record the real update and any shared-library pilot results; do not copy credentials or research text."})
        print("Published and download-verified. Real Sparkle installation verification is still pending.")

    def finish(self, evidence):
        if self.record.has("finished"):
            self.record.verify()
            if read_json(evidence) != read_json(self.record.artifact("installation_evidence")):
                raise ReleaseError("Installation completion is already recorded.")
            print("This release already has verified installation evidence.")
            return
        self.guard()
        if not self.record.has("published"):
            raise ReleaseError("Publish and verify delivery before completing the release.")
        value = read_json(evidence)
        expected = self.record.data["artifacts"]["notarized_app"]["sha256"]
        if (value.get("source_commit") != self.record.data["source_commit"] or
                value.get("build") != self.record.data["release"]["build"] or
                value.get("installed_app_sha256") != expected or not value.get("reviewer", "").strip() or
                not value.get("verified_at", "").strip() or
                any(value.get(key) != "PASS" for key in ["sparkle_install_and_relaunch", "library_preserved", "update_reports_current"]) or
                (self.record.data["shared_library_change"] and value.get("mac_b") != "PASS")):
            raise ReleaseError("Installation evidence is incomplete, refers to another build, or lacks the required second-Mac pilot.")
        installed = Path("/Applications/Syntax.app")
        if tree_hash(installed) != expected:
            raise ReleaseError("Installed Syntax differs from the published notarized app.")
        self.runner.run("Installed signature", ["codesign", "--verify", "--deep", "--strict", installed])
        self.runner.run("Installed ticket", ["xcrun", "stapler", "validate", installed])
        self.runner.run("Installed Gatekeeper", ["spctl", "--assess", "--type", "execute", installed])
        path = self.record.directory / "Installation Evidence.json"
        atomic_json(path, value); self.record.seal("installation_evidence", path)
        self.record.done("finished")
        print("Release complete: published, downloaded, installed and verified.")

    def dmg(self):
        self.guard()
        if not self.record.has("staged"):
            raise ReleaseError("Prepare the notarized signed update before building the optional installer.")
        if self.record.has("dmg"):
            return
        if {"dmg", "dmg_verification"} <= self.record.data["artifacts"].keys():
            self.record.done("dmg", outer_dmg_notarized=False)
            return
        directory = self.fresh_directory("Installer")
        release = self.record.data["release"]
        output = directory / f"Syntax-{release['version']}-{release['build']}.dmg"
        self.script("build_dmg.py", "--app", self.record.artifact("notarized_app"), "--output", output,
                    "--python", self.root / ".build/release-tools/bin/python", "--signing-config",
                    self.root / self.settings["identity_config"])
        self.record.seal_many({"dmg": output, "dmg_verification": output.with_suffix(".verification.json")})
        self.record.done("dmg", outer_dmg_notarized=False)

    def resume(self, submission_id=None):
        if self.record.data.get("compaction_pending"):
            self.compact(); return
        if self.record.has("compacted"):
            self.record.verify()
            print("Release already complete and compacted."); return
        self.guard()
        if not self.record.has("archive"):
            self.prepare_local()
        elif self.record.data.get("apple_submission_started") and not self.record.has("staged"):
            self.resume_apple(submission_id)
        elif self.record.has("published"):
            print("Published. Finish requires evidence of real installation and library preservation.")
        elif self.record.has("staged"):
            print("Ready to publish. Resume never writes to Cloudflare; run publish explicitly.")
        else:
            print("Prepared. Complete QA, then run notarize explicitly; resume never starts an Apple upload.")

    def status(self):
        pending = self.record.data.get("compaction_pending", [])
        if pending:
            for name in self.record.data["artifacts"]:
                if name not in pending: self.record.artifact(name)
        else:
            self.record.verify()
        stages = self.record.data["stages"]
        print(json.dumps({"release": self.record.data["release"], "source_commit": self.record.data["source_commit"],
                          "record": str(self.record.path), "completed_stages": list(stages),
                          "apple_status": self.record.data.get("apple_status", "not submitted"),
                          "published": "published" in stages, "complete": "finished" in stages,
                          "compaction_pending": bool(pending)}, indent=2))

    def compact(self):
        if not self.record.has("finished"):
            raise ReleaseError("Only a completed, installation-verified release can be compacted.")
        # Keep the signed update ZIP/feed, notes, checksums, receipts and optional
        # DMG. Never touch .build, installed apps, production data or other releases.
        names = [name for name in ["candidate", "distribution", "submission_zip", "notarized_app", "notarized_zip"]
                 if name in self.record.data["artifacts"]]
        pending = self.record.data.get("compaction_pending", names)
        for name in self.record.data["artifacts"]:
            if name not in pending: self.record.artifact(name)
        for name in pending:
            path = self.record.inside(self.record.data["artifacts"][name]["path"])
            if path.exists():
                self.record.artifact(name)
        self.record.data["compaction_pending"] = pending; self.record.save()
        for name in pending:
            value = self.record.data["artifacts"][name]
            path = self.record.inside(value["path"])
            if path.exists():
                if path.is_dir(): shutil.rmtree(path)
                else: path.unlink()
        for name in pending:
            self.record.data.setdefault("retired_artifacts", {})[name] = self.record.data["artifacts"].pop(name)
        self.record.data.pop("compaction_pending", None)
        self.record.done("compacted")
        print("Compacted generated working copies. Signed downloads, feed, receipts, notes and build caches retained.")


def doctor(root, online):
    runner = Runner(root=root)
    settings = config(root)
    info = version(root)
    signing = read_json(root / settings["signing_config"])
    identity = read_json(root / settings["identity_config"])["signing_identity"]
    if identity not in runner.capture(["security", "find-identity", "-v", "-p", "codesigning"]):
        raise ReleaseError("The configured Developer ID signing identity is unavailable.")
    profile = plistlib.loads(subprocess.run(["security", "cms", "-D", "-i", str(root / signing["profile"])],
                                           check=True, capture_output=True).stdout)
    if profile["ExpirationDate"] < datetime.now(timezone.utc).replace(tzinfo=None):
        raise ReleaseError("Production provisioning profile expired.")
    entitlements = profile.get("Entitlements", {})
    certificates = {hashlib.sha1(certificate).hexdigest().upper() for certificate in profile.get("DeveloperCertificates", [])}
    app_id = entitlements.get("com.apple.application-identifier") or entitlements.get("application-identifier")
    environments = entitlements.get("com.apple.developer.icloud-container-environment", [])
    if isinstance(environments, str): environments = [environments]
    if (signing.get("team_id") != "3CCKFLGVCW" or signing.get("container") != "iCloud.io.pathways.syntax" or
            signing.get("environment") != "Production" or identity.upper() not in certificates or
            "3CCKFLGVCW" not in profile.get("TeamIdentifier", []) or app_id != "3CCKFLGVCW.io.pathways.syntax" or
            "Production" not in environments or
            "iCloud.io.pathways.syntax" not in entitlements.get("com.apple.developer.icloud-container-identifiers", [])):
        raise ReleaseError("Production signing configuration and provisioning profile do not match Syntax.")
    runner.run("Pinned runtime verification", [sys.executable, root / "script/bootstrap_runtime.py", "--check"])
    if not (root / ".build/artifacts/sparkle/Sparkle/bin/generate_appcast").is_file():
        raise ReleaseError("Resolve the pinned Sparkle package before preparing a release.")
    for tool in ["swift", "node", "npm"]:
        if not shutil.which(tool): raise ReleaseError("Missing build prerequisite: " + tool)
    result = {"status": "PASS", "tracked_release": info, "signing_identity": "available", "production_profile": "available",
              "apple_auth": "not checked", "r2_auth": "not checked", "upload_permission": "not tested", "remote_writes": 0}
    if online:
        runner.capture(["xcrun", "notarytool", "history", "--keychain-profile", settings["apple_profile"], "--output-format", "json"])
        workflow = Workflow(root, runner=runner)
        feed = workflow.remote.feed()
        location = root / "Verification/Release Workflow/Current appcast.xml"
        location.parent.mkdir(parents=True, exist_ok=True); location.write_bytes(feed.data)
        published = workflow.verify_feed(location)
        if workflow.delivery.feed() != feed.data:
            raise ReleaseError("Private delivery and R2 feed bytes differ.")
        result.update(apple_auth="verified", r2_auth="verified", private_delivery="verified", published_release=published)
    atomic_json(root / "Verification/Release Workflow/Preflight.json", result)
    print(json.dumps(result, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="Install pinned release-only tools in .build/release-tools.")
    check = commands.add_parser("doctor", help="Check prerequisites; --online performs read-only authentication checks.")
    check.add_argument("--online", action="store_true")
    prepare = commands.add_parser("prepare", help="Test, build and archive a new committed release; no uploads.")
    prepare.add_argument("--notes", type=Path, required=True)
    prepare.add_argument("--date", default=datetime.now(ZoneInfo("America/Phoenix")).strftime("%Y%m%d"))
    prepare.add_argument("--shared-library-change", action="store_true")
    descriptions = {"status": "Verify artifacts and show completed/pending stages.",
                    "qa-launch": "Open the exact candidate with an isolated test workspace.",
                    "qa": "Record completed interface checks for the exact candidate.",
                    "notarize": "Submit the reviewed app-only archive to Apple (upload).",
                    "resume": "Continue local stages or check an existing Apple submission; no uploads.",
                    "publish": "Upload and verify the ZIP, then conditionally publish its signed feed.",
                    "dmg": "Build the optional local signed installer; no upload.",
                    "finish": "Verify the installed app and record real-update evidence.",
                    "compact": "Remove redundant working copies of a completed release."}
    for name, description in descriptions.items():
        command = commands.add_parser(name, help=description)
        command.add_argument("--release", type=Path, required=True, help="Exact folder under dist/Releases.")
        if name in {"qa", "finish"}: command.add_argument("--evidence", type=Path, required=True)
        if name == "resume": command.add_argument("--submission-id")
    arguments = parser.parse_args(argv)
    if arguments.command == "setup":
        destination = ROOT / ".build/release-tools"
        subprocess.run([sys.executable, "-m", "venv", str(destination)], check=True)
        subprocess.run([str(destination / "bin/python"), "-m", "pip", "install", "-r",
                        str(ROOT / "script/release-requirements.txt")], check=True)
        print("Release tooling installed. No credentials or release artifacts were changed.")
        return
    python = ROOT / ".build/release-tools/bin/python"
    if python.exists() and Path(sys.prefix).resolve() != python.parent.parent.resolve():
        os.execv(str(python), [str(python), str(Path(__file__).resolve()), *(argv if argv is not None else sys.argv[1:])])
    if arguments.command == "doctor":
        doctor(ROOT, arguments.online); return
    with release_lock(ROOT):
        if arguments.command == "prepare":
            Workflow().prepare(arguments.notes, arguments.date, arguments.shared_library_change); return
        directory = arguments.release.resolve()
        if directory.parent != (ROOT / "dist/Releases").resolve() or arguments.release.is_symlink():
            raise ReleaseError("Use an existing release folder directly inside this repository's dist/Releases.")
        workflow = Workflow(record=Record(directory))
        name = arguments.command
        if name == "qa": workflow.qa(arguments.evidence)
        elif name == "qa-launch": workflow.launch_qa()
        elif name == "resume": workflow.resume(arguments.submission_id)
        elif name == "finish": workflow.finish(arguments.evidence)
        else: getattr(workflow, name)()


if __name__ == "__main__":
    try:
        main()
    except (ReleaseError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        # No SDK exceptions (which may include request metadata) reach this UI.
        print("Release stopped: " + str(error), file=sys.stderr)
        sys.exit(1)
