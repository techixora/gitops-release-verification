"""Exercise the Community CLI log contract and public three-file extractor."""
import base64
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
for path in [ROOT / "scripts", ROOT / "community/v0.1.0", ROOT / "community/current"]:
    sys.path.insert(0, str(path))
import community
import reporting_cli
from community_report_note import TRIAL_DESCRIPTION, TRIAL_LABEL, TRIAL_TITLE, TRIAL_URL


class ReportBundleTests(unittest.TestCase):
    def extract(self, output, log):
        return subprocess.run([sys.executable, ROOT / "scripts/extract-reports.py", output],
                              input=log, capture_output=True)

    def test_original_and_successor_emit_identical_json_on_missing_configuration(self):
        with patch.object(sys, "argv", ["ixora", "--target", "/missing", "--approval", "/missing"]):
            results = []
            for entrypoint in (community, reporting_cli):
                result = io.StringIO()
                with patch.object(entrypoint, "now", return_value="2026-01-01T00:00:00Z"):
                    with contextlib.redirect_stdout(result):
                        self.assertEqual(entrypoint.main(), 2)
                results.append(result.getvalue().encode())
        self.assertEqual(results[0].splitlines()[0], results[1].splitlines()[0])
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "historical"
            self.assertEqual(self.extract(output, results[0]).returncode, 0)
            self.assertEqual((output / "report.pdf").read_bytes(), base64.b64decode(results[0].splitlines()[1][11:]))
            self.assertNotIn(TRIAL_URL.encode(), (output / "report.pdf").read_bytes())

    def test_all_verdicts_extract_with_matching_evidence(self):
        for code, verdict in enumerate(("pass", "fail", "inconclusive")):
            with self.subTest(verdict=verdict), tempfile.TemporaryDirectory() as tmp:
                report = {"decision": verdict, "schema_version": 1, "reason": "verification outcome",
                          "started_at": "2026-01-01T00:00:00Z", "finished_at": "2026-01-01T00:00:09Z",
                          "checks": {"registry": "match", "app_response": ["match", "mismatch"]},
                          "samples": [{"time":"2026-01-01T00:00:01Z","verdict":"mismatch",
                                       "reasons":["missing annotation: [input](https://example.invalid)"]}]}
                log = io.StringIO()
                argv = ["ixora", "--target", "target", "--approval", "approval"]
                with (patch.object(sys, "argv", argv), patch.object(reporting_cli, "load", return_value={}),
                      patch.object(reporting_cli, "run", return_value=report), contextlib.redirect_stdout(log)):
                    self.assertEqual(reporting_cli.main(), code)
                raw = log.getvalue().encode()
                output = Path(tmp) / "reports"
                extracted = self.extract(output, raw)
                self.assertEqual(extracted.returncode, 0, extracted.stderr)
                self.assertEqual({p.name for p in output.iterdir()}, {"report.json", "report.pdf", "report.md"})
                self.assertTrue(all(path.stat().st_mode & 0o777 == 0o600 for path in output.iterdir()))
                self.assertEqual((output / "report.json").read_bytes(), raw.splitlines()[0] + b"\n")
                self.assertEqual(json.loads(raw.splitlines()[0]), report)
                pdf = (output / "report.pdf").read_bytes()
                self.assertEqual(pdf, base64.b64decode(raw.splitlines()[1][11:]))
                md = (output / "report.md").read_text()
                for phrase in (TRIAL_TITLE, TRIAL_DESCRIPTION, TRIAL_LABEL, TRIAL_URL):
                    self.assertIn(phrase, md)
                    self.assertIn(phrase.encode("cp1252"), pdf)
                    self.assertNotIn(phrase.encode(), raw.splitlines()[0])
                self.assertIn(b"/Subtype /Image", pdf)
                self.assertIn(b"/Subtype /Link", pdf)
                self.assertIn(f"**Outcome: {verdict.upper()}**", md)
                self.assertIn("[PDF report](report.pdf)", md)
                self.assertIn("[JSON evidence](report.json)", md)
                self.assertIn(r"\[input\]", md)
                self.assertNotIn("[input](https://example.invalid)", md)
                self.assertNotEqual(self.extract(output, raw).returncode, 0)


if __name__ == "__main__":
    unittest.main()
