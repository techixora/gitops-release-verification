import copy
import datetime as dt
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import community as c

def read(path):
    return json.loads(Path(path).read_bytes())

class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.a = read("examples/approval.example.json")
        self.t = read("examples/target.json")
        self.t["release_marker_url"] = "https://sample-api.example.invalid/version"
        self.a["release_marker"] = "tested-build"
        self.stamp = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        def stamp(i): return (self.stamp + dt.timedelta(seconds=i)).isoformat().replace("+00:00", "Z")
        self.times = [stamp(10), stamp(18), stamp(19)]
        self.snapshot = read("healthy.json")["samples"][0]
        self.snapshot["application"]["status"]["reconciledAt"] = stamp(6)
        self.snapshot["application"]["status"]["sync"]["revision"] = self.a["revision"]
        # Reuse fixture shape and bind it to this test's approved inputs.
        from verify import sample
        f = read("healthy.json")["approval"]
        for k in ("app", "app_namespace", "deployment", "namespace", "container", "repository",
                  "index", "platforms", "replicas", "annotations"):
            self.a[k] = copy.deepcopy(f[k])
            if k in self.t: self.t[k] = self.a[k]
        if "deployment_digest" in f: self.a["deployment_digest"] = f["deployment_digest"]
        else: self.a.pop("deployment_digest", None)
        self.snapshot["application"]["metadata"]["annotations"] = self.a["annotations"]
        self.snapshot["observed_at"] = stamp(11)
        self.s2 = copy.deepcopy(self.snapshot)
        self.s2["observed_at"] = stamp(17)
        self.registry = Mock()

    def test_status_matrix(self):
        for values, expected in [([True,True],"pass"), ([False,False],"fail"),
                                 ([True,False],"inconclusive"), ([OSError(),True],"inconclusive")]:
            with self.subTest(values=values):
                report = c.run(self.t, self.a, "", "", observe=Mock(side_effect=[copy.deepcopy(self.snapshot),copy.deepcopy(self.s2)]),
                               registry=self.registry, service=Mock(side_effect=values),
                               sleeper=Mock(), clock=Mock(side_effect=self.times), api_factory=Mock())
                self.assertEqual(report["decision"], expected, report)
                self.assertNotIn("workload_uid", report["samples"][0])

    def test_registry_required(self):
        api = Mock()
        report = c.run(self.t, self.a, "", "", registry=Mock(side_effect=ValueError), clock=Mock(side_effect=self.times),api_factory=api)
        self.assertEqual(report["decision"], "inconclusive")
        api.assert_not_called()

    def test_manifest_hash_and_fresh_marker(self):
        b = b'{"schemaVersion":2}'
        d = "sha256:" + hashlib.sha256(b).hexdigest()
        with patch.object(c, "read_https", return_value=b):
            self.assertEqual(c.manifest("registry.example.invalid/team/app",d), {"schemaVersion":2})
            with self.assertRaises(ValueError): c.manifest("registry.example.invalid/team/app","sha256:"+"0"*64)
        with patch.object(c, "read_https", return_value=b'{"release_id":"build-A"}') as get:
            self.assertTrue(c.marker_check(self.t["release_marker_url"],"build-A"))
            self.assertFalse(c.marker_check(self.t["release_marker_url"],"build-B"))
            self.assertNotEqual(get.call_args_list[0][0][0], get.call_args_list[1][0][0])

    def test_report_entrypoint_and_extract(self):
        out = subprocess.run(["python3","community.py","--target","nonexistent","--approval","nonexistent"], capture_output=True)
        self.assertEqual(out.returncode, 2, out.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"reports"
            subprocess.run(["python3","extract-reports.py",str(p)], input=out.stdout, check=True)
            txt = subprocess.check_output(["pdftotext",str(p/"report.pdf"),"-"]).decode()
            self.assertIn("Outcome: INCONCLUSIVE", txt)
            self.assertEqual(read(p/"report.json")["decision"],"inconclusive")
            self.assertEqual((p/"report.pdf").stat().st_mode & 0o777, 0o600)

if __name__ == "__main__":
    unittest.main()
