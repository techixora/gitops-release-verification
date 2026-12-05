#!/usr/bin/env python3
"""Collect evidence from the exact Kubernetes Job recorded by a trusted CI step."""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from gate import bounded, decide, load, no_duplicates, result

DNS = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
UID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TERMINAL = {"Complete", "Failed"}

class Hold(ValueError):
    pass

def poll(read, limit):
    deadline = time.monotonic() + limit
    while True:
        job, state = read()
        if state:
            return job, state
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Hold("job_did_not_finish")
        time.sleep(min(2, remaining))

def run(a):
    if not DNS.fullmatch(a.namespace) or a.namespace in {
        "default", "kube-system", "kube-public", "kube-node-lease"
    } or not DNS.fullmatch(a.job) or not UID.fullmatch(a.uid):
        raise Hold("invalid_staging_job_identity")
    if a.reports.exists() or a.reports.is_symlink():
        raise Hold("reports_directory_already_exists")
    base = ["kubectl", "--context", a.context, "--namespace", a.namespace, "--request-timeout=10s"]

    def k(*args):
        try:
            return subprocess.run(base + list(args), check=True, capture_output=True, timeout=12).stdout
        except (OSError, subprocess.SubprocessError):
            raise Hold("kubernetes_read_failed") from None

    def obj(*args):
        raw = k(*args)
        if len(raw) > 2_000_000:
            raise Hold("kubernetes_response_too_large")
        return json.loads(raw, object_pairs_hook=no_duplicates)

    def read():
        job = obj("get", "job", a.job, "-o", "json")
        meta = job["metadata"]
        if (meta["name"], meta["namespace"], meta["uid"]) != (a.job, a.namespace, a.uid):
            raise Hold("job_uid_mismatch")
        state = TERMINAL.intersection(c["type"] for c in job.get("status", {}).get("conditions", [])
                                      if c.get("status") == "True")
        if len(state) > 1:
            raise Hold("conflicting_job_status")
        return job, next(iter(state), None)

    _, state = poll(read, a.wait_seconds)
    pods = obj("get", "pods", "-l", f"batch.kubernetes.io/controller-uid={a.uid}", "-o", "json")
    names = pods["items"]
    if len(names) != 1:
        raise Hold("expected_one_verifier_pod")
    pod = names[0]["metadata"]["name"]
    if not DNS.fullmatch(pod):
        raise Hold("invalid_pod_name")

    def pod_state(p):
        m = p["metadata"]
        own = [o for o in m.get("ownerReferences", []) if o.get("controller") is True]
        if (m["name"], m["namespace"]) != (pod, a.namespace) or not UID.fullmatch(m["uid"]):
            raise Hold("invalid_verifier_pod_identity")
        if len(own) != 1 or (own[0].get("uid"), own[0].get("name"), own[0].get("kind")) != (
                a.uid, a.job, "Job"):
            raise Hold("pod_not_owned_by_expected_job")
        statuses = [s for s in p.get("status", {}).get("containerStatuses", []) if s.get("name") == "verifier"]
        if len(statuses) != 1:
            raise Hold("missing_verifier_container_status")
        exit_code = statuses[0].get("state", {}).get("terminated", {}).get("exitCode")
        if type(exit_code) is not int or exit_code not in (0, 1, 2):
            raise Hold("verifier_did_not_return_a_result")
        return m["uid"], exit_code

    identity = pod_state(names[0])
    if identity != pod_state(obj("get", "pod", pod, "-o", "json")):
        raise Hold("verifier_pod_identity_changed")
    logs = k("logs", pod, "-c", "verifier")
    if not logs or len(logs) > 2_000_000:
        raise Hold("missing_or_oversized_verifier_log")
    if identity != pod_state(obj("get", "pod", pod, "-o", "json")) or read()[1] != state:
        raise Hold("job_or_pod_changed_during_collection")
    proc = subprocess.run([sys.executable, "-I", "-c", "import sys;sys.path.insert(0,sys.argv.pop(1));import extract_reports",
                           str(Path(__file__).resolve().parent), str(a.reports)],
                          input=logs, capture_output=True, timeout=10)
    if proc.returncode:
        raise Hold("missing_or_invalid_verifier_reports")
    report = load(a.reports/"report.json")
    if {"pass": 0, "fail": 1, "inconclusive": 2}.get(report.get("decision")) != identity[1]:
        raise Hold("report_disagrees_with_container_exit_code")
    approval = load(a.approval)
    if approval.get("namespace") != a.namespace:
        raise Hold("approval_namespace_mismatch")
    r = decide(approval, report, bounded(a.reports/"report.pdf", 2_000_000),
               state, a.submitted_at, datetime.now(timezone.utc))
    return dict(r, job_uid=a.uid, pod_uid=identity[0])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("context", "namespace", "job", "uid", "submitted-at"):
        p.add_argument("--"+arg, required=True)
    p.add_argument("--approval", type=Path, required=True)
    p.add_argument("--reports", type=Path, required=True)
    p.add_argument("--wait-seconds", type=int, choices=range(0, 181), default=120, metavar="0..180")
    a = p.parse_args()
    try:
        r = run(a)
    except Hold as exc:
        r = result("hold", str(exc))
    except (OSError, KeyError, TypeError, ValueError, RecursionError, subprocess.SubprocessError):
        r = result("hold", "missing_or_invalid_evidence")
    print(json.dumps(r, separators=(",", ":")))
    return 0 if r["promotion"] == "allow" else 1

if __name__ == "__main__":
    sys.exit(main())
