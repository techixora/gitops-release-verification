"""Offline smoke checks for the public manifest renderers."""
import json
import pathlib
import subprocess
import sys
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "config/samples/target.example.json"
APPROVAL = ROOT / "config/samples/approval.example.json"
IMAGE = "registry.example.invalid/techixora/gitops-release-verifier@sha256:b041bb17560b1029a8f635bb96d499d450cc283a4b7a545f35a7fadfa8525eca"

def render(script, *args):
    return json.loads(subprocess.check_output([sys.executable, ROOT / "scripts" / script, *args]))

class PublicSetup(unittest.TestCase):
    def test_read_only_rbac(self):
        result = render("render-access.py", "--target", TARGET)
        expected = yaml.safe_load((ROOT / "config/rbac/access.example.yaml").read_text())
        self.assertEqual(result, expected)
        for item in result["items"]:
            for rule in item.get("rules", []):
                self.assertLessEqual(set(rule["verbs"]), {"get", "list"})
                self.assertNotIn("secrets", rule["resources"])
                self.assertNotIn("*", rule["resources"])

    def test_verifier_job(self):
        result = render("render-run.py", "--target", TARGET, "--approval", APPROVAL, "--image", IMAGE, "--run", "example")
        job = yaml.safe_load((ROOT / "k8s/job.yaml").read_text())
        expected = yaml.safe_load((ROOT / "config/configmaps/verification-inputs.example.yaml").read_text())
        expected["items"].append(job)
        self.assertEqual(result, expected)
        self.assertEqual([r["kind"] for r in result["items"]], ["ConfigMap", "ConfigMap", "Job"])
        pod = result["items"][-1]["spec"]["template"]["spec"]
        self.assertEqual(pod["containers"][0]["image"], IMAGE)
        self.assertEqual(pod["serviceAccountName"], "release-verifier")

if __name__ == "__main__":
    unittest.main()
