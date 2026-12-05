import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runtime" / "src"))
from gate import decide

def stamp(t):
    return t.isoformat().replace("+00:00", "Z")

class GateTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        iso = lambda seconds: stamp(self.now + timedelta(seconds=seconds))
        verifier = patch("gate.permits", return_value=True)
        self.permits = verifier.start()
        self.addCleanup(verifier.stop)
        self.approval = dict(namespace="pilot-staging", app="addon-staging", revision="a"*40, index="sha256:"+"1"*64,
                             deployment_digest="sha256:"+"2"*64, after=iso(-30), deadline=iso(120))
        self.report = dict(schema_version=1, decision="pass", started_at=iso(-15), finished_at=iso(-5),
                           approved_index=self.approval["index"],
                           approved_deployment_digest=self.approval["deployment_digest"],
                           checks=dict(registry="match", app_response=["match","match"]),
                           samples=[dict(revision="a"*40,time=iso(t),verdict="match") for t in (-14,-7)])
        self.submitted = iso(-16)
        self.pdf = b"%PDF-1.4\n%%EOF\n"

    def check(self, state="Complete", submitted=None):
        return decide(self.approval, self.report, self.pdf, state, submitted or self.submitted, self.now)

    def test_pass(self):
        self.assertEqual(self.check()["promotion"], "allow")

    def test_unauthorized_release_holds_even_with_passing_evidence(self):
        self.permits.return_value = False
        self.assertEqual(self.check()["code"], "license_not_authorized")
        self.permits.assert_called_once_with("pilot-staging", "addon-staging")

    def test_absent_scope_holds(self):
        del self.approval["app"]
        self.assertEqual(self.check()["code"], "license_not_authorized")
        self.permits.assert_not_called()

    def test_mismatch(self):
        self.report["decision"] = "fail"
        self.assertEqual(self.check("Failed")["code"], "release_mismatch")

    def test_inconclusive(self):
        self.report["decision"] = "inconclusive"
        self.assertEqual(self.check("Failed")["code"], "verification_inconclusive")

    def test_pass_from_non_complete_job_holds(self):
        for state in ("Missing","Failed"):
            self.assertEqual(self.check(state)["promotion"], "hold")

    def test_prior_job_pass_holds(self):
        self.assertEqual(self.check(submitted=stamp(self.now - timedelta(seconds=3)))["code"],
                         "stale_or_out_of_window_evidence")

    def test_finished_after_observation_holds(self):
        self.report["finished_at"] = stamp(self.now + timedelta(seconds=10))
        self.assertEqual(self.check()["promotion"], "hold")

    def test_wrong_digest_holds(self):
        self.approval["index"] = "sha256:"+"3"*64
        self.assertEqual(self.check()["code"], "report_does_not_match_approved_digest")

    def test_wrong_revision_holds_even_with_matching_digest(self):
        self.approval["revision"] = "b"*40
        self.assertEqual(self.check()["code"], "wrong_git_revision_or_observation")

    def test_missing_live_response_holds(self):
        self.report["checks"]["app_response"] = ["match"]
        self.assertEqual(self.check()["promotion"], "hold")

    def test_missing_pdf_holds(self):
        self.pdf = b""
        self.assertEqual(self.check()["code"], "missing_or_invalid_pdf")

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            a, r, p = (d/f for f in ("approval.json","report.json","report.pdf"))
            a.write_text(json.dumps(self.approval))
            r.write_text(json.dumps(self.report))
            p.write_bytes(self.pdf)
            cmd=[sys.executable,str(Path(__file__).resolve().parents[2] / "runtime" / "src" / "gate.py"),"--approval",str(a),"--report",str(r),
                 "--pdf",str(p),"--job-state","Complete","--submitted-at",self.submitted]
            first = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(first.returncode, 1, first.stderr+first.stdout)
            self.assertEqual(json.loads(first.stdout)["code"], "license_not_authorized")
            r.write_text('{"decision":"fail","decision":"pass"}')
            second = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(second.returncode, 1)
            self.assertEqual(json.loads(second.stdout)["promotion"], "hold")
            r.unlink()
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 1)

    @unittest.skipUnless(os.environ.get("REHEARSAL_DIR"), "retained rehearsal reports not supplied")
    def test_replay_of_retained_real_rehearsal_reports(self):
        root = Path(os.environ["REHEARSAL_DIR"])
        for case, state, expected in (("clean-match", "Complete", "allow"),
                                      ("stale-response", "Failed", "hold")):
            with self.subTest(case=case):
                docs = root/(case+"-reports")
                report = json.loads((docs/"report.json").read_text())
                start = datetime.fromisoformat(report["started_at"].replace("Z","+00:00"))
                end = datetime.fromisoformat(report["finished_at"].replace("Z","+00:00"))
                approval = dict(namespace="pilot-staging", app="addon-staging", revision=report["samples"][0]["revision"], index=report["approved_index"],
                                deployment_digest=report["approved_deployment_digest"],
                                after=stamp(start-timedelta(seconds=10)), deadline=stamp(end+timedelta(seconds=10)))
                verdict = decide(approval, report, (docs/"report.pdf").read_bytes(),
                                 state, stamp(start-timedelta(seconds=1)), end)
                self.assertEqual(verdict["promotion"], expected)

if __name__ == "__main__":
    unittest.main()
