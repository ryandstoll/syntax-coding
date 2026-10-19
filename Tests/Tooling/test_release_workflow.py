"""Release failure/retry tests use tiny fictional bundles and in-memory services."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "script"))
import release
from release_support import (Record, ReleaseError, atomic_json, audit_bundle, feed_item,
                             release_lock, sha256, source_commit, tree_hash, version)
from release_transport import RemoteFeed

COMMIT = "a" * 40


def feed(build=41, version="0.19.0", data=b"signed ZIP"):
    return (f'<rss xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle"><channel><item>'
            f'<sparkle:version>{build}</sparkle:version><sparkle:shortVersionString>{version}</sparkle:shortVersionString>'
            f'<enclosure url="https://updates.eighthclimelabs.com/syntax/releases/Syntax-{version}-{build}.zip" '
            f'length="{len(data)}" sparkle:edSignature="fictional-signature" /></item></channel></rss>').encode()


class MemoryRemote:
    def __init__(self):
        self.current = RemoteFeed(feed(), '"before"')
        self.archives = {}
        self.writes = []
        self.lose_archive_response = False
        self.lose_feed_response = False

    def feed(self): return self.current
    def head(self, key): return {} if key in self.archives else None

    def ensure_archive(self, key, path):
        data = path.read_bytes()
        if key in self.archives and self.archives[key] != data:
            raise ReleaseError("Archive exists with different bytes")
        if key not in self.archives:
            self.archives[key] = data; self.writes.append("zip")
        if self.lose_archive_response:
            self.lose_archive_response = False
            raise ReleaseError("Connection lost after ZIP PUT")
        return {"sha256": sha256(path), "bytes": len(data)}

    def publish_feed(self, data, previous):
        if self.current.etag != previous.etag:
            raise ReleaseError("Conditional write refused")
        self.current = RemoteFeed(data, '"after"')
        self.writes.append("feed")
        if self.lose_feed_response:
            self.lose_feed_response = False
            raise ReleaseError("Connection lost after feed PUT")


class MemoryDelivery:
    def __init__(self, remote):
        self.remote, self.fail = remote, False
        self.verified = []

    def feed(self): return self.remote.current.data

    def archive(self, url, path):
        if self.fail: raise ReleaseError("Download failed")
        assert self.remote.archives["syntax/releases/" + path.name] == path.read_bytes()
        self.verified.append(url)
        return {"full_sha256": sha256(path), "ranges": "PASS", "unauthenticated": 401}


class FakeRunner:
    def __init__(self, root):
        self.root, self.record = root, None
        self.env = {}
        self.commands = []
        self.fail_once = None
        self.apple_status = "Accepted"

    def capture(self, arguments):
        args = list(map(str, arguments))
        self.commands.append(args)
        if "--show-bin-path" in args: return str(self.root / "binary")
        if "info" in args:
            return json.dumps({"id": args[3] if args[0] == "xcrun" else "", "name": self.record.artifact("submission_zip").name,
                               "status": self.apple_status})
        if "history" in args:
            return json.dumps({"history": [{"id": "01234567-89ab-cdef-0123-456789abcdef",
                                            "name": self.record.artifact("submission_zip").name,
                                            "createdDate": self.record.data["apple_submission_started"]}]})
        raise AssertionError(args)

    def run(self, label, arguments, cwd=None):
        args = list(map(str, arguments))
        self.commands.append(args)
        if self.fail_once == label:
            self.fail_once = None
            raise ReleaseError("Interrupted " + label)
        option = lambda name: Path(args[args.index(name) + 1])
        if label == "package_app":
            app = option("--output")
            (app / "Contents/MacOS").mkdir(parents=True)
            (app / "Contents/MacOS/Syntax").write_bytes(b"fictional compiled app")
            (app / "Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "0.20.0", "CFBundleVersion": "42"}))
        elif label == "prepare_distribution":
            out = option("--output")
            archive = out / "Syntax-0.20.0-42-For Notarization.zip"
            archive.write_bytes(b"fictional submission ZIP")
            atomic_json(out / "Distribution Preparation.json", {"submission_zip": str(archive)})
        elif label == "Copy accepted candidate":
            shutil.copytree(Path(args[1]), Path(args[2]))
        elif label == "Staple Apple ticket":
            (Path(args[-1]) / "Contents/CodeResources").write_bytes(b"fictional Apple ticket")
        elif label == "verify_release":
            app = option("--app")
            archive = app.parent / "notarized.zip"
            archive.write_bytes(b"signed ZIP")
            atomic_json(app.parent / "Release Verification.json", {"zip": str(archive)})
        elif label == "prepare_sparkle_update":
            out = option("--output"); out.mkdir()
            archive = out / "Syntax-0.20.0-42.zip"
            shutil.copy2(option("--zip"), archive)
            (out / "appcast.xml").write_bytes(feed(42, "0.20.0", archive.read_bytes()))
            atomic_json(out / "Publication.json", {"status": "STAGED_NOT_PUBLISHED"})


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="syntax-release-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        for name in ["Release", "Resources", "Runtime", ".build"]:
            (self.root / name).mkdir(parents=True)
        actual = Path(__file__).resolve().parents[2]
        shutil.copy2(actual / "Release/Configuration.json", self.root / "Release/Configuration.json")
        shutil.copy2(actual / "Resources/Update Configuration.json", self.root / "Resources/Update Configuration.json")
        atomic_json(self.root / "Release.json", {"version": "0.20.0", "build": 42})
        atomic_json(self.root / "Release/QA Checklist.json", [{"id": "synthetic-qa", "check": "Fictional QA"}])
        (self.root / "Signing").mkdir()
        atomic_json(self.root / "Signing/Distribution.json", {"signing_identity":"fictional identity"})
        self.notes = self.root / "Release/42.html"; self.notes.write_text("<p>Fictional release</p>")
        self.remote = MemoryRemote(); self.delivery = MemoryDelivery(self.remote)
        self.runner = FakeRunner(self.root)
        self.workflow = release.Workflow(self.root, runner=self.runner, remote=self.remote, delivery=self.delivery)
        self.addCleanup(patch.stopall)
        patch("release.source_commit", return_value=COMMIT).start()
        patch("release.git_output", return_value="Release/42.html").start()
        patch("sys.stdout", io.StringIO()).start()

    @property
    def record(self): return self.workflow.record

    def prepare(self, pilot=False):
        self.workflow.prepare(self.notes, "20261019", pilot)

    def qa(self):
        evidence = self.record.directory / "test QA.json"
        value = json.loads((self.record.directory / "QA Evidence.template.json").read_text())
        value.update(reviewer="Fictional tester", reviewed_at="2026-10-19T12:00:00Z", checks={"synthetic-qa": "PASS"})
        atomic_json(evidence, value)
        self.workflow.qa(evidence)

    def stage(self):
        self.prepare(); self.qa()
        self.record.data["apple_submission_started"] = "2026-10-19T12:00:00+00:00"
        self.record.save()
        self.workflow.resume()

    def test_existing_apple_profile_override_is_local_and_cannot_retarget_storage(self):
        atomic_json(self.root / "Release/Credentials.private.json", {"apple_profile":"Existing team profile"})
        self.assertEqual(release.config(self.root)["apple_profile"],"Existing team profile")
        atomic_json(self.root / "Release/Credentials.private.json", {"r2_bucket":"other"})
        with self.assertRaises(ReleaseError):release.config(self.root)

    def test_complete_local_pipeline_stops_before_upload_and_requires_qa(self):
        self.prepare()
        self.assertTrue(self.record.has("archive"))
        self.assertEqual(self.remote.writes, [])
        self.assertTrue(any("-c" in command and "release" in command for command in self.runner.commands))
        with self.assertRaisesRegex(ReleaseError, "QA"):
            self.workflow.notarize()
        with self.assertRaisesRegex(ReleaseError, "Notarize"):
            self.workflow.publish()
        self.qa(); self.workflow.resume()
        self.assertFalse(self.record.data.get("apple_submission_started"))

    def test_interrupted_build_resumes_and_preserves_passed_tests(self):
        self.runner.fail_once = "Release compilation"
        with self.assertRaises(ReleaseError): self.prepare()
        self.assertTrue(self.record.has("tests"))
        tests_before = sum(command[:2] == ["bash", "script/test.sh"] for command in self.runner.commands)
        self.workflow.resume()
        self.assertTrue(self.record.has("archive"))
        self.assertEqual(tests_before, sum(command[:2] == ["bash", "script/test.sh"] for command in self.runner.commands))

    def test_crash_after_sealing_candidate_or_archive_does_not_rebuild_them(self):
        self.prepare()
        original = dict(self.record.data["artifacts"])
        self.record.data["stages"].pop("candidate")
        self.record.data["stages"].pop("archive")
        self.record.save()
        commands = len(self.runner.commands)
        self.workflow.resume()
        self.assertEqual(self.record.data["artifacts"], original)
        self.assertEqual(len(self.runner.commands), commands)
        self.assertTrue(self.record.has("archive"))

    def test_crash_after_sealing_notarized_and_signed_outputs_is_reconciled(self):
        self.stage()
        original = dict(self.record.data["artifacts"])
        self.record.data["stages"].pop("staged")
        self.record.data["stages"].pop("notarized")
        self.record.save()
        commands = len(self.runner.commands)
        self.workflow.resume()
        self.assertTrue(self.record.has("staged"))
        self.assertEqual(self.record.data["artifacts"], original)
        new_commands = self.runner.commands[commands:]
        self.assertFalse(any("submit" in command or "staple" in command for command in new_commands))
        self.assertEqual(self.remote.writes, [])

    def test_notarize_records_intent_before_upload_and_reconciles_lost_response(self):
        self.prepare(); self.qa()
        def uncertain(arguments, **kwargs):
            self.assertTrue(self.record.data.get("apple_submission_started"))
            self.assertEqual(arguments[:3], ["xcrun", "notarytool", "submit"])
            kwargs["stdout"].write(json.dumps({"id": "01234567-89ab-cdef-0123-456789abcdef"}))
            return subprocess.CompletedProcess(arguments, 1)
        with patch("release.subprocess.run", side_effect=uncertain) as submitted:
            with self.assertRaisesRegex(ReleaseError, "reconcile"): self.workflow.notarize()
            self.assertEqual(submitted.call_count, 1)
        self.workflow.resume()
        self.assertTrue(self.record.has("staged"))
        self.assertEqual(self.remote.writes, [])

    def test_changed_payload_during_stapling_is_rejected(self):
        self.prepare(); self.qa()
        self.record.data["apple_submission_started"] = "2026-10-19T12:00:00+00:00"; self.record.save()
        original = self.runner.run
        def mutate(label, arguments, cwd=None):
            original(label, arguments, cwd)
            if label == "Staple Apple ticket":
                (Path(arguments[-1]) / "Contents/MacOS/Syntax").write_bytes(b"changed app")
        self.runner.run = mutate
        with self.assertRaisesRegex(ReleaseError, "payload changed"): self.workflow.resume()
        self.assertFalse(self.record.has("notarized")); self.assertEqual(self.remote.writes, [])

    def test_candidate_changes_invalidate_review_and_submission(self):
        self.prepare(); self.qa()
        app = self.record.artifact("candidate")
        (app / "Contents/MacOS/Syntax").write_bytes(b"changed after review")
        with self.assertRaisesRegex(ReleaseError, "artifact changed"): self.workflow.notarize()
        self.assertFalse(self.record.data.get("apple_submission_started"))

    def test_incomplete_or_wrong_candidate_qa_is_rejected(self):
        self.prepare()
        path = self.record.directory / "QA Evidence.template.json"
        with self.assertRaisesRegex(ReleaseError, "QA must"): self.workflow.qa(path)
        self.qa()
        value = json.loads((self.record.directory / "QA Evidence.json").read_text())
        value["candidate_sha256"] = "wrong"; atomic_json(path, value)
        with self.assertRaises(ReleaseError): self.workflow.qa(path)

    def test_accepted_apple_submission_reconciles_without_resubmitting(self):
        self.stage()
        self.assertTrue(self.record.has("staged"))
        self.assertEqual(self.remote.writes, [])
        self.assertFalse(any("submit" in command for command in self.runner.commands))
        candidate = self.record.artifact("candidate")
        notarized = self.record.artifact("notarized_app")
        self.assertEqual(tree_hash(candidate, without_ticket=True), tree_hash(notarized, without_ticket=True))
        self.assertNotEqual(tree_hash(candidate), tree_hash(notarized))

    def test_rejected_and_pending_apple_jobs_never_stage_or_publish(self):
        self.prepare(); self.qa()
        self.record.data["apple_submission_started"] = "2026-10-19T12:00:00+00:00"; self.record.save()
        self.runner.apple_status = "In Progress"; self.workflow.resume()
        self.assertFalse(self.record.has("apple_accepted"))
        self.runner.apple_status = "Invalid"
        with self.assertRaisesRegex(ReleaseError, "rejected"): self.workflow.resume()
        self.assertFalse(self.record.has("staged")); self.assertEqual(self.remote.writes, [])

    def test_publish_orders_zip_and_download_checks_before_feed(self):
        self.stage(); self.workflow.publish()
        self.assertEqual(self.remote.writes, ["zip", "feed"])
        self.assertEqual(len(self.delivery.verified), 1)
        self.assertTrue(self.record.has("published")); self.assertFalse(self.record.has("finished"))
        self.assertEqual(self.record.artifact("previous_feed").read_bytes(), feed())

    def test_failed_delivery_leaves_previous_feed_live(self):
        self.stage(); self.delivery.fail = True
        with self.assertRaises(ReleaseError): self.workflow.publish()
        self.assertEqual(self.remote.current.data, feed()); self.assertEqual(self.remote.writes, ["zip"])
        self.delivery.fail = False; self.workflow.publish()
        self.assertEqual(self.remote.writes, ["zip", "feed"])

    def test_lost_zip_response_retries_without_overwrite(self):
        self.stage(); self.remote.lose_archive_response = True
        with self.assertRaises(ReleaseError): self.workflow.publish()
        self.workflow.publish()
        self.assertEqual(self.remote.writes, ["zip", "feed"])

    def test_lost_feed_response_reconciles_exact_feed_without_second_put(self):
        self.stage(); self.remote.lose_feed_response = True
        with self.assertRaises(ReleaseError): self.workflow.publish()
        self.assertFalse(self.record.has("published"))
        self.workflow.publish()
        self.assertTrue(self.record.has("published")); self.assertEqual(self.remote.writes, ["zip", "feed"])

    def test_remote_feed_change_or_replaced_same_bytes_stops_publication(self):
        self.stage()
        self.remote.current = RemoteFeed(feed(), '"changed-etag"')
        with self.assertRaisesRegex(ReleaseError, "live feed changed"): self.workflow.publish()
        self.remote.current = RemoteFeed(feed(99, "1.0.0"), '"newer"')
        with self.assertRaises(ReleaseError): self.workflow.publish()
        self.assertEqual(self.remote.writes, [])

    def test_feed_put_uses_original_etag_even_if_race_occurs_after_zip_checks(self):
        self.stage()
        original = self.delivery.archive
        def race(url, path):
            result = original(url, path)
            self.remote.current = RemoteFeed(feed(99, "1.0.0"), '"race"')
            return result
        self.delivery.archive = race
        with self.assertRaisesRegex(ReleaseError, "Conditional"): self.workflow.publish()
        self.assertEqual(self.remote.writes, ["zip"])

    def test_changed_staged_zip_prevents_any_remote_writes(self):
        self.stage()
        self.record.artifact("update_zip").write_bytes(b"changed ZIP")
        with self.assertRaisesRegex(ReleaseError, "artifact changed"): self.workflow.publish()
        self.assertEqual(self.remote.writes, [])

    def test_duplicate_local_build_and_published_build_are_refused(self):
        self.prepare()
        with self.assertRaisesRegex(ReleaseError, "already has local"): self.prepare()
        shutil.rmtree(self.root / "dist/Releases")
        self.remote.current = RemoteFeed(feed(42, "0.20.0"), '"published"')
        with self.assertRaisesRegex(ReleaseError, "Increase Release.json"): self.prepare()

    def test_wrong_source_stops_resume(self):
        self.prepare()
        with patch("release.source_commit", side_effect=ReleaseError("source changed")):
            with self.assertRaisesRegex(ReleaseError, "source changed"): self.workflow.resume()

    def test_completion_requires_actual_install_and_optional_mac_b(self):
        self.stage(); self.workflow.publish()
        path = self.record.directory / "Installation Evidence.template.json"
        with self.assertRaisesRegex(ReleaseError, "incomplete"): self.workflow.finish(path)
        value = json.loads(path.read_text())
        value.update(reviewer="Fictional tester", verified_at="2026-10-19", sparkle_install_and_relaunch="PASS",
                     library_preserved="PASS", update_reports_current="PASS", mac_b="NOT RUN")
        atomic_json(path, value)
        self.record.data["shared_library_change"] = True; self.record.save()
        with self.assertRaisesRegex(ReleaseError, "second-Mac"): self.workflow.finish(path)
        value["mac_b"] = "PASS"; atomic_json(path, value)
        expected = value["installed_app_sha256"]
        with patch("release.tree_hash", side_effect=lambda p,**kw: "different" if str(p)=="/Applications/Syntax.app" else tree_hash(p,**kw)):
            with self.assertRaisesRegex(ReleaseError, "Installed Syntax differs"): self.workflow.finish(path)
        with patch("release.tree_hash", side_effect=lambda p,**kw: expected if str(p)=="/Applications/Syntax.app" else tree_hash(p,**kw)): self.workflow.finish(path)
        self.assertTrue(self.record.has("finished"))

    def test_compaction_only_after_completion_and_keeps_signed_downloads_and_sentinels(self):
        self.stage()
        with self.assertRaises(ReleaseError): self.workflow.compact()
        self.workflow.publish()
        self.record.done("finished")  # Synthetic completion for this filesystem-only check.
        outside = self.root / ".build/keep"; outside.write_text("keep")
        self.workflow.compact()
        self.record.verify()
        self.assertTrue(self.record.has("compacted"))
        self.assertEqual(outside.read_text(), "keep")
        self.assertTrue(self.record.artifact("update_zip").exists())
        self.assertTrue(self.record.artifact("previous_feed").exists())
        self.assertFalse((self.record.directory / "Candidate/Syntax.app").exists())

    def test_interrupted_compaction_resumes_without_touching_other_releases(self):
        self.stage(); self.workflow.publish(); self.record.done("finished")
        other = self.root / "dist/Releases/Keep"; other.mkdir(); (other / "keep").write_text("keep")
        names = ["candidate", "distribution", "submission_zip", "notarized_app", "notarized_zip"]
        self.record.data["compaction_pending"] = names; self.record.save()
        shutil.rmtree(self.record.artifact("candidate"))
        self.workflow.resume()
        self.record.verify()
        self.assertTrue(self.record.has("compacted"))
        self.assertEqual((other / "keep").read_text(), "keep")


class RecordAndSourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="syntax-record-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_versions_reject_boolean_negative_and_non_numeric_values(self):
        for value in [{"version": "next", "build": 42}, {"version": "1.0.0", "build": True},
                      {"version": "1.0.0", "build": 0}, {"version": "1.0.0", "build": "42"}]:
            atomic_json(self.root / "Release.json", value)
            with self.assertRaises(ReleaseError): version(self.root)

    def test_record_detects_changes_and_escaping_symlinks(self):
        record = Record.create(self.root / "Release", {})
        app = record.directory / "App"; app.mkdir(); (app / "file").write_text("one")
        record.seal("app", app); record.verify()
        (app / "file").write_text("two")
        with self.assertRaises(ReleaseError): record.verify()
        (app / "link").symlink_to(self.root)
        with self.assertRaises(ReleaseError): tree_hash(app)

    def test_initialization_and_group_sealing_persist_all_or_none(self):
        record = Record.create(self.root / "Release", {}, initial_files={"notes": ("Notes.html", b"fictional")})
        self.assertEqual(record.artifact("notes").read_bytes(), b"fictional")
        first = record.directory / "First"; first.write_bytes(b"first")
        with self.assertRaises(OSError): record.seal_many({"first": first, "missing": record.directory / "Missing"})
        self.assertNotIn("first", Record(record.directory).data["artifacts"])
        with self.assertRaises(ReleaseError): Record.create(self.root / "Unsafe", {}, initial_files={"bad": ("../escape", b"bad")})
        self.assertFalse((self.root / "Unsafe").exists())

    def test_audit_rejects_research_media_models_and_credentials(self):
        app = self.root / "App"; app.mkdir()
        for name in ["Workspace.sqlite-wal", "Preferences.json", "Secret.p12", "model.safetensors", "Interview.m4a"]:
            file = app / name; file.write_text("fixture")
            with self.assertRaises(ReleaseError): audit_bundle(app)
            file.unlink()

    def test_only_outer_ticket_is_excluded_from_payload_identity(self):
        app = self.root / "App"; (app / "Contents/_CodeSignature").mkdir(parents=True)
        resource = app / "Contents/_CodeSignature/CodeResources"; resource.write_text("signed resources")
        before = tree_hash(app, without_ticket=True)
        (app / "Contents/CodeResources").write_text("ticket")
        self.assertEqual(before, tree_hash(app, without_ticket=True))
        resource.write_text("changed signed resources")
        self.assertNotEqual(before, tree_hash(app, without_ticket=True))

    def test_nested_release_commands_are_locked_out(self):
        with release_lock(self.root):
            with self.assertRaisesRegex(ReleaseError, "Another release"):
                with release_lock(self.root): pass

    def test_real_git_clean_commit_and_dirty_file_checks(self):
        def git(*args):
            return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("config", "user.name", "Fictional release test")
        git("config", "user.email", "fixture@example.invalid")
        file = self.root / "source.txt"; file.write_text("fixture")
        git("add", "source.txt"); git("commit", "-qm", "Synthetic fixture")
        commit = source_commit(self.root)
        self.assertEqual(len(commit), 40)
        with self.assertRaises(ReleaseError): source_commit(self.root, "wrong")
        file.write_text("changed")
        with self.assertRaisesRegex(ReleaseError, "Commit"): source_commit(self.root)

    def test_bad_or_missing_feed_identity_is_rejected(self):
        for data in [b"not XML", b"<rss/>", feed().replace(b">41<", b">bogus<")]:
            with self.assertRaises(ReleaseError): feed_item(data)


if __name__ == "__main__": unittest.main()
