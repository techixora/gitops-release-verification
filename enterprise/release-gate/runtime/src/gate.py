#!/usr/bin/env python3
"""Decide whether to allow promotion using evidence from the current staging Job."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from license_check import permits

DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z")

class Invalid(ValueError):
    pass

def date(value):
    if not isinstance(value, str) or not STAMP.fullmatch(value):
        raise Invalid("invalid_utc_timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")

def bounded(path, limit):
    with path.open("rb") as f:
        value = f.read(limit + 1)
    if len(value) > limit:
        raise Invalid("artifact_too_large")
    return value

def no_duplicates(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise Invalid("duplicate_json_key")
        result[k] = v
    return result

def load(path):
    return json.loads(bounded(path, 262144), object_pairs_hook=no_duplicates)

def result(state, code, outcome=None):
    return {"schema_version": 1, "promotion": state, "code": code, "verifier_decision": outcome}

def decide(approval, report, pdf, job_state, submitted_at, now):
    try:
        if not isinstance(approval, dict) or not isinstance(report, dict):
            raise Invalid("invalid_document")
        namespace, app = approval.get("namespace"), approval.get("app")
        if not isinstance(namespace, str) or not isinstance(app, str) or not permits(namespace, app):
            return result("hold", "license_not_authorized")
        if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
            raise Invalid("unsupported_report_schema")
        after, deadline, submitted = date(approval["after"]), date(approval["deadline"]), date(submitted_at)
        start, end = date(report["started_at"]), date(report["finished_at"])
        if not after <= submitted <= start <= end <= now <= deadline:
            raise Invalid("stale_or_out_of_window_evidence")
        revision = approval["revision"]
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise Invalid("invalid_approved_revision")
        for src, dst in (("index", "approved_index"), ("deployment_digest", "approved_deployment_digest")):
            value = approval[src]
            if not isinstance(value, str) or not DIGEST.fullmatch(value) or report.get(dst) != value:
                raise Invalid("report_does_not_match_approved_digest")
        if not pdf.startswith(b"%PDF-") or not pdf.endswith(b"%%EOF\n"):
            raise Invalid("missing_or_invalid_pdf")
        decision = report["decision"]
        if decision == "fail" and job_state == "Failed":
            return result("hold", "release_mismatch", decision)
        if decision == "inconclusive" and job_state == "Failed":
            return result("hold", "verification_inconclusive", decision)
        if decision != "pass" or job_state != "Complete":
            raise Invalid("job_and_report_do_not_confirm_pass")
        checks = report["checks"]
        if checks["registry"] != "match" or checks["app_response"] != ["match", "match"]:
            raise Invalid("missing_registry_or_live_response_match")
        samples = report["samples"]
        if not isinstance(samples, list) or len(samples) != 2:
            raise Invalid("two_observations_required")
        first, last = (date(sample["time"]) for sample in samples)
        if not start <= first <= last <= end or (last - first).total_seconds() < 5:
            raise Invalid("invalid_observation_window")
        if any(s.get("revision") != revision or s.get("verdict") != "match" for s in samples):
            raise Invalid("wrong_git_revision_or_observation")
        return result("allow", "approved_release_verified", decision)
    except Invalid as e:
        return result("hold", str(e))
    except (KeyError, TypeError, AttributeError, ValueError):
        return result("hold", "malformed_or_incomplete_evidence")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approval", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    p.add_argument("--pdf", required=True, type=Path)
    p.add_argument("--job-state", required=True, choices=("Complete", "Failed", "Missing"))
    p.add_argument("--submitted-at", required=True, help="Trusted UTC timestamp from this CI run's Job submission")
    args = p.parse_args()
    try:
        r = decide(load(args.approval), load(args.report), bounded(args.pdf, 2_000_000),
                   args.job_state, args.submitted_at, datetime.now(timezone.utc))
    except (OSError, RecursionError, ValueError):
        r = result("hold", "missing_or_unreadable_evidence")
    print(json.dumps(r, separators=(",", ":")))
    return 0 if r["promotion"] == "allow" else 1

if __name__ == "__main__":
    sys.exit(main())
