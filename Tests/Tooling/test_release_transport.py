"""No live credentials/network. Exercise SDK requests and private-download checks."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "script"))
from release_support import ReleaseError, sha256
from release_transport import Delivery, FEED_KEY, NoRedirects, ORIGIN, R2, allowed_key, keychain, r2_credentials

try:
    import boto3
    from botocore.config import Config
    from botocore.response import StreamingBody
    from botocore.stub import ANY, Stubber
except ImportError:
    boto3 = None

KEY = "syntax/releases/Syntax-0.20.0-42.zip"


@unittest.skipUnless(boto3, "Run with .build/release-tools/bin/python to test the pinned S3 SDK.")
class SDKTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="syntax-sdk-test-")
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "Release.zip"; self.path.write_bytes(b"fictional release bytes")
        self.client = boto3.client("s3", endpoint_url="https://fictional.example.invalid", region_name="auto",
                                   aws_access_key_id="FICTIONAL_ACCESS", aws_secret_access_key="FICTIONAL_SECRET",
                                   config=Config(request_checksum_calculation="when_required"))
        self.stub = Stubber(self.client); self.stub.activate(); self.addCleanup(self.stub.deactivate)
        self.remote = R2(self.client, "fictional-test-bucket")

    def body(self, data): return StreamingBody(io.BytesIO(data), len(data))
    def get(self, data):
        self.stub.add_response("get_object", {"Body": self.body(data)}, {"Bucket": "fictional-test-bucket", "Key": KEY})

    def test_new_archive_put_is_conditional_and_verified_from_full_bytes(self):
        self.stub.add_client_error("head_object", service_error_code="404", http_status_code=404,
                                   expected_params={"Bucket": "fictional-test-bucket", "Key": KEY})
        self.stub.add_response("put_object", {"ETag": '"zip"'}, {
            "Bucket": "fictional-test-bucket", "Key": KEY, "Body": ANY, "ContentLength": self.path.stat().st_size,
            "ContentType": "application/zip", "CacheControl": "private, no-store",
            "Metadata": {"sha256": sha256(self.path)}, "IfNoneMatch": "*"})
        self.get(self.path.read_bytes())
        result = self.remote.ensure_archive(KEY, self.path)
        self.assertEqual(result["sha256"], sha256(self.path))
        self.stub.assert_no_pending_responses()

    def test_existing_matching_archive_is_reconciled_without_put(self):
        self.stub.add_response("head_object", {"ContentLength": self.path.stat().st_size}, {"Bucket": "fictional-test-bucket", "Key": KEY})
        self.get(self.path.read_bytes())
        self.remote.ensure_archive(KEY, self.path)
        self.stub.assert_no_pending_responses()

    def test_existing_different_archive_is_never_overwritten(self):
        self.stub.add_response("head_object", {}, {"Bucket": "fictional-test-bucket", "Key": KEY})
        self.get(b"another release")
        with self.assertRaisesRegex(ReleaseError, "never overwritten"):
            self.remote.ensure_archive(KEY, self.path)
        self.stub.assert_no_pending_responses()

    def test_feed_put_uses_exact_previous_etag(self):
        from release_transport import RemoteFeed
        self.stub.add_response("put_object", {}, {"Bucket": "fictional-test-bucket", "Key": FEED_KEY,
            "Body": ANY, "ContentLength": 4, "ContentType": "application/rss+xml; charset=utf-8",
            "CacheControl": "private, no-store", "IfMatch": '"previous"'})
        self.remote.publish_feed(b"feed", RemoteFeed(b"previous", '"previous"'))
        self.stub.assert_no_pending_responses()

    def test_conditional_failure_has_no_unsafe_retry(self):
        from release_transport import RemoteFeed
        self.stub.add_client_error("put_object", service_error_code="PreconditionFailed", http_status_code=412)
        with self.assertRaisesRegex(ReleaseError, "conditional write refused"):
            self.remote.publish_feed(b"feed", RemoteFeed(b"previous", '"previous"'))

    def test_feed_size_and_etag_are_validated(self):
        for response in [{"Body": self.body(b"feed")}, {"Body": self.body(b"x" * (1024 * 1024 + 1)), "ETag": '"etag"'}]:
            self.stub.add_response("get_object", response)
            with self.assertRaises(ReleaseError): self.remote.feed()


class Response(io.BytesIO):
    def __init__(self, data=b"", status=200, headers=None):
        super().__init__(data); self.status = status; self.headers = headers or {}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="syntax-delivery-test-")
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "Release.zip"; self.path.write_bytes(b"fictional release" * 120)
        self.delivery = Delivery("FICTIONAL_TOKEN")
        self.calls = []
        self.wrong_range = False; self.wrong_download = False; self.public_access = False
        self.delivery.opener = self

    def open(self, request, timeout):
        self.calls.append(request)
        if not request.has_header("Authorization"):
            return Response(status=200 if self.public_access else 401)
        if request.full_url.endswith("appcast.xml"): return Response(b"fictional feed")
        data = self.path.read_bytes()
        if request.method == "HEAD": return Response(headers={"Content-Length": str(len(data))})
        byte_range = request.get_header("Range")
        if byte_range:
            start, end = map(int, byte_range.removeprefix("bytes=").split("-"))
            return Response(data[start:end + 1], status=206,
                            headers={"Content-Range": "wrong" if self.wrong_range else f"bytes {start}-{end}/{len(data)}"})
        return Response(b"corrupt" if self.wrong_download else data)

    def test_authorized_full_head_ranges_and_unauthorized_checks(self):
        result = self.delivery.archive(ORIGIN + "/" + KEY, self.path)
        self.assertEqual(result["full_sha256"], sha256(self.path))
        self.assertEqual(result["unauthenticated"], 401)
        self.assertEqual(len(self.calls), 5)
        self.assertFalse(self.calls[0].has_header("Authorization"))

    def test_bad_download_range_or_public_access_stops(self):
        for attribute in ["wrong_range", "wrong_download", "public_access"]:
            setattr(self, attribute, True)
            with self.assertRaises(ReleaseError): self.delivery.archive(ORIGIN + "/" + KEY, self.path)
            setattr(self, attribute, False)

    def test_redirects_and_unapproved_destinations_never_receive_tokens(self):
        for url in ["https://other.example/syntax/appcast.xml", ORIGIN + "/syntax/.access/id.json",
                    ORIGIN + "/syntax/appcast.xml?token=bad", ORIGIN + ":444/syntax/appcast.xml",
                    "http://updates.eighthclimelabs.com/syntax/appcast.xml"]:
            with self.assertRaises(ReleaseError): self.delivery.request(url)
        self.assertEqual(self.calls, [])
        self.assertIsNone(NoRedirects().redirect_request(None, None, 302, "Found", {}, "https://other.example"))

    def test_feed_is_read_only_and_checks_unauthorized_rejection(self):
        self.assertEqual(self.delivery.feed(), b"fictional feed")
        self.assertEqual([request.method for request in self.calls], ["HEAD", "GET"])


class CredentialAndScopeTests(unittest.TestCase):
    def test_keychain_uses_login_and_never_puts_secret_in_arguments(self):
        result = subprocess.CompletedProcess([], 0, stdout=b"FICTIONAL_SECRET\n", stderr=b"")
        with patch("release_transport.subprocess.run", return_value=result) as run:
            self.assertEqual(keychain("Fictional service", "Fictional account", secret=True), "FICTIONAL_SECRET")
        args = run.call_args.args[0]
        self.assertTrue(args[-1].endswith("/Library/Keychains/login.keychain-db"))
        self.assertNotIn("FICTIONAL_SECRET", args)

    def test_r2_keychain_pairs_account_with_secret_without_logging(self):
        with patch("release_transport.keychain", side_effect=['"acct"<blob>="FICTIONAL_ACCESS"', "FICTIONAL_SECRET"]):
            self.assertEqual(r2_credentials({"r2_keychain_service": "Fictional"}), ("FICTIONAL_ACCESS", "FICTIONAL_SECRET"))

    def test_no_access_record_deletion_or_unrelated_bucket_key_api(self):
        for key in [".access/record.json", "syntax/.access/record.json", "other/appcast.xml", "syntax/../appcast.xml"]:
            with self.assertRaises(ReleaseError): allowed_key(key)
        self.assertFalse(hasattr(R2, "delete"))

    def test_sdk_errors_cannot_expose_credentials(self):
        class Client:
            def head_object(self, **kwargs): raise RuntimeError("Authorization: FICTIONAL_SECRET")
        with self.assertRaises(ReleaseError) as result: R2(Client(), "fixture").head(KEY)
        self.assertNotIn("FICTIONAL_SECRET", str(result.exception))


@unittest.skipUnless(shutil.which("node"), "Node is a release prerequisite.")
class RealSignatureTests(unittest.TestCase):
    def test_official_feed_format_and_archive_signatures_reject_changed_bytes(self):
        verifier = Path(__file__).resolve().parents[2] / "script/verify_sparkle.mjs"
        with tempfile.TemporaryDirectory(prefix="syntax-signature-test-") as temporary:
            folder = Path(temporary)
            # This fresh fictional key is never saved; production signing keys
            # and Keychain entries are not accessed by these tests.
            script = r'''
              const fs = require('node:fs'), c = require('node:crypto');
              const {publicKey, privateKey} = c.generateKeyPairSync('ed25519');
              const key = publicKey.export({type:'spki',format:'der'}).subarray(-32).toString('base64');
              const archive = Buffer.from('fictional release bytes'), feed = Buffer.from('<rss>fictional</rss>\n');
              const signature = c.sign(null, archive, privateKey).toString('base64');
              fs.writeFileSync(process.argv[1]+'/Release.zip', archive);
              fs.writeFileSync(process.argv[1]+'/appcast.xml', Buffer.concat([feed,Buffer.from('<!-- sparkle-signatures:\nedSignature: '+c.sign(null,feed,privateKey).toString('base64')+'\nlength: '+feed.length+'\n-->\n')]));
              console.log(JSON.stringify({key,signature,length:archive.length}));
            '''
            data = json.loads(subprocess.run(["node", "-e", script, str(folder)], check=True, capture_output=True, text=True).stdout)
            def verify(*arguments):
                return subprocess.run(["node", str(verifier), data["key"], *map(str, arguments)], capture_output=True).returncode
            self.assertEqual(verify(folder / "appcast.xml"), 0)
            self.assertEqual(verify(folder / "Release.zip", data["signature"], data["length"]), 0)
            self.assertNotEqual(verify(folder / "Release.zip", data["signature"], data["length"] + 1), 0)
            (folder / "Release.zip").write_bytes(b"changed release bytes")
            self.assertNotEqual(verify(folder / "Release.zip", data["signature"], len(b"changed release bytes")), 0)
            file = folder / "appcast.xml"; file.write_bytes(file.read_bytes().replace(b"fictional", b"changed!!", 1))
            self.assertNotEqual(verify(file), 0)


if __name__ == "__main__": unittest.main()
