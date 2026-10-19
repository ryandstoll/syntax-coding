"""Local release records and invariants. No credentials or network operations here."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SPARKLE = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"


class ReleaseError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text())


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".release-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as output:
            json.dump(value, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def version(root=ROOT):
    value = read_json(root / "Release.json")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(value.get("version", ""))):
        raise ReleaseError("Release.json requires a numeric major.minor.patch version.")
    if type(value.get("build")) is not int or value["build"] < 1:
        raise ReleaseError("Release.json requires a positive integer build number.")
    return value


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_hash(folder, *, without_ticket=False):
    """Include relative paths, file bytes, symlink targets and executable modes."""
    folder = Path(folder).resolve()
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        # stapler adds the outer app's ticket here. Its signed resource manifest
        # at Contents/_CodeSignature/CodeResources is always included.
        if without_ticket and relative == "Contents/CodeResources":
            continue
        mode = stat.S_IMODE(path.lstat().st_mode)
        if path.is_symlink():
            if not path.resolve().is_relative_to(folder):
                raise ReleaseError("The app contains a link outside its bundle.")
            record = [relative, mode, "link", os.readlink(path)]
        elif path.is_file():
            record = [relative, mode, "file", sha256(path)]
        elif path.is_dir():
            record = [relative, mode, "directory"]
        else:
            raise ReleaseError("The app contains an unsupported filesystem entry.")
        digest.update(json.dumps(record, separators=(",", ":")).encode() + b"\n")
    return digest.hexdigest()


def audit_bundle(folder):
    """Reject known research/account state and unexpected media, models or secrets."""
    forbidden = {"Setup Progress.json", "Model Downloads.json", "AI Settings.json", "Preferences.json",
                 "State.json", "Cloud Connection.json", "Cloud Change Token", "Libraries.json",
                 "Projects", "Recordings", "Recording Recovery", "AI Results", "Originals",
                 "Drafts", "Private Update Access", "auth.json", "Library.json", "Storage State.json", "Coding Inputs.jsonl", ".aws", ".env", "credentials"}
    suffixes = {".p8", ".p12", ".pfx", ".key", ".keychain", ".keychain-db", ".safetensors", ".gguf",
                ".m4a", ".mp3", ".mp4", ".mov", ".wav", ".syntax"}
    for path in Path(folder).rglob("*"):
        if (path.name in forbidden or path.suffix.lower() in suffixes or
                (path.name.startswith("Workspace.sqlite") or path.name.startswith("Research.sqlite") or path.suffix==".syntaxlibrary") or path.name.endswith(".activation-code.txt")):
            raise ReleaseError("Bundle audit found research, credentials, media or downloaded model state.")
    return tree_hash(folder)


def git_output(root, *arguments):
    return subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def source_commit(root, expected=None):
    if git_output(root, "status", "--porcelain", "--untracked-files=normal"):
        raise ReleaseError("Commit the intended source changes before preparing or continuing a release.")
    commit = git_output(root, "rev-parse", "HEAD")
    if expected and commit != expected:
        raise ReleaseError("Source commit changed. Resume from the recorded commit; do not mix releases.")
    return commit


def feed_item(data):
    try:
        root = ET.fromstring(data)
        items = root.findall("./channel/item")
        if not items:
            raise ValueError()
        candidates = []
        for item in items:
            enclosure = item.find("enclosure")
            if enclosure is None:
                raise ValueError()
            build = item.findtext(SPARKLE + "version") or enclosure.get(SPARKLE + "version")
            short = item.findtext(SPARKLE + "shortVersionString") or enclosure.get(SPARKLE + "shortVersionString")
            if not build or not build.isdigit() or not re.fullmatch(r"\d+\.\d+\.\d+", short or ""):
                raise ValueError()
            candidates.append({"build": int(build), "version": short, "url": enclosure.get("url"),
                               "signature": enclosure.get(SPARKLE + "edSignature"),
                               "length": int(enclosure.get("length", "0"))})
        return max(candidates, key=lambda item: item["build"])
    except (ET.ParseError, TypeError, ValueError):
        raise ReleaseError("The appcast is invalid or has no numeric release identity.") from None


@contextmanager
def release_lock(root=ROOT):
    location = root / "dist/Releases"
    location.mkdir(parents=True, exist_ok=True)
    with (location / ".workflow.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReleaseError("Another release command is running. Wait for it to finish.") from None
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


class Record:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.path = self.directory / "Release Record.json"
        self.data = read_json(self.path)
        if self.data.get("format") != 1:
            raise ReleaseError("Unsupported release record.")

    @classmethod
    def create(cls, directory, data, initial_files=None):
        directory = Path(directory)
        directory.parent.mkdir(parents=True, exist_ok=True)
        if directory.exists():
            raise ReleaseError("Release folder already exists; preserve it.")
        # The release becomes visible only once its record and initial inputs
        # are complete. Interrupted initialization cannot consume a build number.
        with tempfile.TemporaryDirectory(prefix=".release-initialize-", dir=directory.parent) as temporary:
            stage = Path(temporary)
            artifacts = {}
            for name, (relative, contents) in (initial_files or {}).items():
                if Path(relative).is_absolute() or ".." in Path(relative).parts:
                    raise ReleaseError("Initial artifact path escapes the release folder.")
                path = stage / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("wb") as output:
                    output.write(contents); output.flush(); os.fsync(output.fileno())
                artifacts[name] = {"path": relative, "sha256": sha256(path), "directory": False}
            atomic_json(stage / "Release Record.json", {"format": 1, "created": now(), "stages": {},
                                                        "artifacts": artifacts, "events": [], **data})
            stage.rename(directory)
            parent = os.open(directory.parent, os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        return cls(directory)

    def save(self):
        atomic_json(self.path, self.data)

    def event(self, name, **details):
        self.data["events"].append({"at": now(), "event": name, **details})
        self.save()

    def done(self, stage, **details):
        self.data["stages"][stage] = {"at": now(), **details}
        self.save()

    def has(self, stage):
        return stage in self.data["stages"]

    def inside(self, relative):
        path = self.directory / relative
        if not path.resolve().is_relative_to(self.directory):
            raise ReleaseError("Artifact path escapes the release folder.")
        return path

    def seal(self, name, path):
        self.seal_many({name: path})

    def seal_many(self, paths):
        values = {}
        for name, path in paths.items():
            path = Path(path)
            relative = path.relative_to(self.directory).as_posix()
            self.inside(relative)
            fingerprint = tree_hash(path) if path.is_dir() else sha256(path)
            value = {"path": relative, "sha256": fingerprint, "directory": path.is_dir()}
            previous = self.data["artifacts"].get(name)
            if previous and previous != value:
                raise ReleaseError("An already recorded artifact changed; preserve it and investigate.")
            values[name] = value
        self.data["artifacts"].update(values)
        self.save()

    def artifact(self, name):
        value = self.data["artifacts"].get(name)
        if not value:
            raise ReleaseError("Required artifact is not recorded: " + name)
        path = self.inside(value["path"])
        if not path.exists():
            raise ReleaseError("A recorded artifact is missing: " + name)
        actual = tree_hash(path) if value["directory"] else sha256(path)
        if actual != value["sha256"]:
            raise ReleaseError("A recorded artifact changed: " + name)
        return path

    def verify(self):
        for name in self.data["artifacts"]:
            self.artifact(name)


class Runner:
    def __init__(self, record=None, root=ROOT):
        self.root, self.record = Path(root), record
        self.env = dict(os.environ, DEVELOPER_DIR="/Applications/Xcode.app/Contents/Developer",
                        CLANG_MODULE_CACHE_PATH=str(root / ".build/ModuleCache"))

    def run(self, label, arguments, cwd=None):
        directory = self.record.directory / "Logs" if self.record else self.root / "Verification/Release Workflow"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (label + ".log")
        print(label + "…", flush=True)
        with path.open("a") as log:
            log.write("\n" + now() + "\n"); log.flush()
            result = subprocess.run(list(map(str, arguments)), cwd=cwd or self.root, env=self.env,
                                    stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise ReleaseError(f"{label} failed. See {path}")
        if self.record:
            self.record.event("command_passed", command=label)

    def capture(self, arguments):
        result = subprocess.run(list(map(str, arguments)), cwd=self.root, env=self.env,
                                capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise ReleaseError("Release prerequisite command failed (exit " + str(result.returncode) + ").")
        return result.stdout
