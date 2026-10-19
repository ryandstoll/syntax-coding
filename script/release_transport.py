"""Keychain-backed R2 and private delivery adapters. Never log credential values."""
from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request

from release_support import ReleaseError, sha256

FEED_KEY = "syntax/appcast.xml"
ORIGIN = "https://updates.eighthclimelabs.com"
ARCHIVE_KEY = re.compile(r"syntax/releases/Syntax-\d+\.\d+\.\d+-[1-9]\d*\.zip")


def allowed_key(key):
    if key != FEED_KEY and not ARCHIVE_KEY.fullmatch(key):
        raise ReleaseError("The release uploader only accesses Syntax appcasts and release ZIPs.")


def keychain(service, account=None, secret=False):
    # Explicit login keychain: iCloud Passwords is a separate store and cannot be
    # queried by this CLI. Secret output is captured in memory, never inherited.
    command = ["/usr/bin/security", "find-generic-password", "-s", service]
    if account:
        command += ["-a", account]
    if secret:
        command += ["-w"]
    command += [str(Path.home() / "Library/Keychains/login.keychain-db")]
    try:
        result = subprocess.run(command, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise ReleaseError("Keychain access timed out. Handle any macOS access prompt, then retry.") from None
    if result.returncode:
        raise ReleaseError(f"Cannot read the login Keychain item ‘{service}’ (status {result.returncode}).")
    return result.stdout.decode().rstrip("\r\n")


def r2_credentials(settings):
    service = settings["r2_keychain_service"]
    metadata = keychain(service)
    match = re.search(r'"acct"<blob>="([^"\n]+)"', metadata)
    if not match:
        raise ReleaseError("The R2 Keychain item's Account field must contain its Access Key ID.")
    account = match.group(1)
    secret = keychain(service, account, secret=True)
    if not account or not secret:
        raise ReleaseError("The R2 Keychain credential is incomplete.")
    return account, secret


def delivery_token(settings):
    value = keychain(settings["delivery_keychain_service"], settings["delivery_keychain_account"], secret=True)
    if not re.fullmatch(r"snt_[a-f0-9]{32}_[A-Za-z0-9_-]{43}", value):
        raise ReleaseError("The release Mac's private-update activation is invalid.")
    return value


@dataclass
class RemoteFeed:
    data: bytes
    etag: str


class R2:
    """Only single-object conditional writes; no delete, ACL or access-record API."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    @classmethod
    def connect(cls, settings):
        try:
            import boto3
            from botocore.config import Config
        except ImportError:
            raise ReleaseError("Run ‘python3 script/release.py setup’ to install the pinned release tools.") from None
        access, secret = r2_credentials(settings)
        # Explicit credentials prevent ambient AWS profiles, instance metadata or
        # another project's authentication from being used by accident.
        client = boto3.client("s3", endpoint_url=f"https://{settings['r2_account_id']}.r2.cloudflarestorage.com",
                              region_name="auto", aws_access_key_id=access, aws_secret_access_key=secret,
                              config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                                            retries={"mode": "standard", "total_max_attempts": 3},
                                            connect_timeout=15, read_timeout=120,
                                            request_checksum_calculation="when_required",
                                            response_checksum_validation="when_required",
                                            user_agent_extra="Syntax-Release-Workflow/1.0"))
        return cls(client, settings["r2_bucket"])

    def call(self, method, key, **arguments):
        allowed_key(key)
        try:
            return getattr(self.client, method)(Bucket=self.bucket, Key=key, **arguments)
        except Exception as error:
            response = getattr(error, "response", {})
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            code = response.get("Error", {}).get("Code")
            if status == 404 or code in {"NoSuchKey", "NotFound", "404"}:
                return None
            if status in {409, 412}:
                raise ReleaseError("R2 conditional write refused: the remote object changed. No overwrite was attempted.") from None
            # SDK exception strings and request headers are deliberately excluded.
            raise ReleaseError("R2 operation failed" + (f" (HTTP {status})" if status else "") + ". Retry to reconcile its outcome.") from None

    def head(self, key):
        return self.call("head_object", key)

    def feed(self):
        response = self.call("get_object", FEED_KEY)
        if response is None:
            raise ReleaseError("Existing private feed is missing; bootstrap requires a separate review.")
        try:
            data = response["Body"].read(1024 * 1024 + 1)
        finally:
            response["Body"].close()
        if len(data) > 1024 * 1024 or not response.get("ETag"):
            raise ReleaseError("Unexpected remote feed size or missing ETag.")
        return RemoteFeed(data, response["ETag"])

    def digest(self, key):
        response = self.call("get_object", key)
        if response is None:
            raise ReleaseError("The remote release ZIP is missing.")
        digest = hashlib.sha256()
        count = 0
        try:
            for chunk in iter(lambda: response["Body"].read(1024 * 1024), b""):
                digest.update(chunk); count += len(chunk)
        finally:
            response["Body"].close()
        return digest.hexdigest(), count

    def ensure_archive(self, key, path):
        if not ARCHIVE_KEY.fullmatch(key):
            raise ReleaseError("Invalid release archive key.")
        path = Path(path)
        digest, size = sha256(path), path.stat().st_size
        existing = self.head(key)
        if existing is None:
            with path.open("rb") as source:
                self.call("put_object", key, Body=source, ContentLength=size, ContentType="application/zip",
                          CacheControl="private, no-store", Metadata={"sha256": digest}, IfNoneMatch="*")
        remote_digest, remote_size = self.digest(key)
        if remote_digest != digest or remote_size != size:
            raise ReleaseError("Remote release bytes differ. Existing release ZIPs are never overwritten.")
        return {"key": key, "sha256": digest, "bytes": size}

    def publish_feed(self, data, previous):
        self.call("put_object", FEED_KEY, Body=io.BytesIO(data), ContentLength=len(data),
                  ContentType="application/rss+xml; charset=utf-8", CacheControl="private, no-store",
                  IfMatch=previous.etag)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class Delivery:
    def __init__(self, token):
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirects())

    def request(self, url, *, authorized=True, method="GET", headers=None):
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != "https" or parts.netloc != "updates.eighthclimelabs.com" or
                parts.query or parts.fragment or not parts.path.startswith("/syntax/")):
            raise ReleaseError("Private update requests must stay on the configured update host.")
        allowed_key(parts.path.lstrip("/"))
        values = {"User-Agent": "Syntax-Release-Workflow/1.0", **(headers or {})}
        if authorized:
            values["Authorization"] = "Bearer " + self.token
        try:
            return self.opener.open(urllib.request.Request(url, method=method, headers=values), timeout=120)
        except urllib.error.HTTPError as error:
            return error
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ReleaseError("Private delivery request failed. No authorization headers were logged.") from None

    def check_unauthorized(self, url):
        with self.request(url, authorized=False, method="HEAD") as response:
            if response.status != 401:
                raise ReleaseError("Unauthenticated delivery must return HTTP 401.")

    def feed(self):
        url = ORIGIN + "/" + FEED_KEY
        self.check_unauthorized(url)
        with self.request(url) as response:
            if response.status != 200:
                raise ReleaseError("Authenticated feed download failed.")
            data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise ReleaseError("Unexpected delivery feed size.")
            return data

    def archive(self, url, path):
        path = Path(path)
        size = path.stat().st_size
        self.check_unauthorized(url)
        with self.request(url, method="HEAD") as response:
            if response.status != 200 or response.headers.get("Content-Length") != str(size):
                raise ReleaseError("Private ZIP HEAD check failed.")
        with self.request(url) as response:
            if response.status != 200:
                raise ReleaseError("Private ZIP download failed.")
            digest, count = hashlib.sha256(), 0
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                digest.update(chunk); count += len(chunk)
        if count != size or digest.hexdigest() != sha256(path):
            raise ReleaseError("Private ZIP download does not match the signed artifact.")
        for start, end in [(0, min(size, 1024) - 1), (max(0, size - 1024), size - 1)]:
            with self.request(url, headers={"Range": f"bytes={start}-{end}"}) as response:
                with path.open("rb") as source:
                    source.seek(start); expected = source.read(end - start + 1)
                if (response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{size}" or
                        response.read(len(expected) + 1) != expected):
                    raise ReleaseError("Private ZIP byte-range verification failed.")
        return {"full_sha256": digest.hexdigest(), "bytes": size, "head": "PASS", "ranges": "PASS", "unauthenticated": 401}
