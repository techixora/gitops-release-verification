#!/usr/bin/env python3
"""Verify one approved staging release and emit the Community report bundle."""
import argparse
import base64
import json

from collect import load, now
from community import SA, run
from reports_pdf import make_pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--approval", required=True)
    parser.add_argument("--token-file", default=str(SA / "token"))
    parser.add_argument("--ca-file", default=str(SA / "ca.crt"))
    args = parser.parse_args()
    try:
        target, approval = load(args.target), load(args.approval)
        report = run(target, approval, args.token_file, args.ca_file)
    except (OSError, ValueError, TypeError, KeyError):
        stamp = now()
        report = {
            "schema_version": 1, "started_at": stamp, "finished_at": stamp,
            "decision": "inconclusive", "reason": "configuration could not be loaded",
            "checks": {"registry": "not verified", "app_response": []},
        }
    print(json.dumps(report, sort_keys=True, separators=(",", ":")), flush=True)
    print("PDF_BASE64 " + base64.b64encode(make_pdf(report)).decode("ascii"), flush=True)
    return {"pass": 0, "fail": 1, "inconclusive": 2}[report["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
