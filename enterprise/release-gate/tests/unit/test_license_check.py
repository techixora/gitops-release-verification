import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runtime" / "src"))
from license_check import permits

class LicenseCheckTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.key = self.work / "test-private"
        self.public = self.work / "test-public"
        self.bundle = self.work / "test-license"
        self.data = dict(version=1, product="gitops-release-verification",
                         feature="release-gate", namespace="staging", app="sample",
                         not_before="2026-01-01T00:00:00Z", expires="2026-02-01T00:00:00Z")
        self.now = datetime(2026, 1, 15, tzinfo=timezone.utc)
        self.run_ssl("genpkey", "-algorithm", "ED25519", "-out", str(self.key))
        self.run_ssl("pkey", "-in", str(self.key), "-pubout", "-out", str(self.public))

    def run_ssl(self, *args):
        return subprocess.run(["openssl", *args], capture_output=True, check=True).stdout

    def sign(self, payload=None):
        msg = self.work / "payload"
        raw = payload if payload is not None else json.dumps(self.data).encode()
        msg.write_bytes(raw)
        sig = self.run_ssl("pkeyutl", "-sign", "-inkey", str(self.key), "-rawin", "-in", str(msg))
        body = dict(payload=base64.b64encode(raw).decode(), signature=base64.b64encode(sig).decode())
        self.bundle.write_text(json.dumps(body))
        return body

    def check(self, app="sample", now=None):
        return permits("staging", app, license_file=self.bundle, public_key=self.public, now=now or self.now)

    def test_valid(self):
        self.sign()
        self.assertTrue(self.check())

    def test_missing(self):
        self.assertFalse(self.check())

    def test_wrong_scope(self):
        self.sign()
        self.assertFalse(self.check(app="another"))

    def test_expiry(self):
        self.sign()
        self.assertFalse(self.check(now=datetime(2026, 2, 1, tzinfo=timezone.utc)))

    def test_future(self):
        self.sign()
        self.assertFalse(self.check(now=datetime(2025, 12, 31, tzinfo=timezone.utc)))

    def test_tampered(self):
        signed = self.sign()
        self.data["expires"] = "2027-02-01T00:00:00Z"
        signed["payload"] = base64.b64encode(json.dumps(self.data).encode()).decode()
        self.bundle.write_text(json.dumps(signed))
        self.assertFalse(self.check())

    def test_wrong_feature(self):
        self.data["feature"] = "different"
        self.sign()
        self.assertFalse(self.check())

    def test_unavailable_verifier(self):
        self.sign()
        with patch("license_check.subprocess.run", side_effect=FileNotFoundError):
            self.assertFalse(self.check())

    def test_duplicate_claim(self):
        self.sign(json.dumps(self.data).encode().replace(b'"version": 1', b'"version": 2, "version": 1'))
        self.assertFalse(self.check())
