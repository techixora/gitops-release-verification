#!/usr/bin/env python3
"""Extract the verifier log into a new private JSON, PDF and Markdown report directory."""
import base64
import json
import os
from pathlib import Path
import string
import sys

from community_report_note import TRIAL_DESCRIPTION, TRIAL_LABEL, TRIAL_TITLE, TRIAL_URL


def plain(value):
    """Render evidence as literal Markdown text, including user-defined annotation names."""
    text = " ".join(str(value).split())
    return "".join("\\" + ch if ch in string.punctuation else ch for ch in text)


def markdown(report):
    checks = report["checks"]
    responses = ", ".join(plain(state) for state in checks["app_response"])
    lines = [
        "# Tech Ixora GitOps Release Verification",
        "",
        f"**Outcome: {report['decision'].upper()}**",
        "",
        plain(report["reason"]),
        "",
        f"Started (UTC): {plain(report['started_at'])}  ",
        f"Finished (UTC): {plain(report['finished_at'])}",
        "",
        "## Verification checks",
        "",
        f"- Registry: {plain(checks['registry'])}",
        f"- Fresh application responses: {responses or 'not verified'}",
    ]
    samples = report.get("samples", [])
    if samples:
        for index, sample in enumerate(samples, start=1):
            lines.append(
                f"- Deployment and owned pods, observation {index} "
                f"({plain(sample['time'])}): {plain(sample['verdict'])}"
            )
            for reason in sample["reasons"]:
                lines.append(f"  - {plain(reason)}")
    else:
        lines.append("- Declared deployment and owned pods: not verified")
    lines.extend([
        "",
        "[PDF report](report.pdf) · [JSON evidence](report.json)",
        "",
        "---",
        "",
        f"**{TRIAL_TITLE}** {TRIAL_DESCRIPTION} [**{TRIAL_LABEL}**]({TRIAL_URL})",
        "",
    ])
    return "\n".join(lines).encode("utf-8")


def main():
    data = sys.stdin.buffer.read(2_000_001)
    if len(data) > 2_000_000:
        sys.exit("Verifier log exceeded size limit")
    lines = data.splitlines()
    if len(lines) != 2 or not lines[1].startswith(b"PDF_BASE64 "):
        sys.exit("Expected one complete verifier log with JSON and PDF")
    try:
        report = json.loads(lines[0])
        if (not isinstance(report, dict) or report.get("schema_version") != 1 or
                report.get("decision") not in ("pass", "fail", "inconclusive")):
            sys.exit("Unknown report format")
        pdf = base64.b64decode(lines[1][11:], validate=True)
        md = markdown(report)
    except (ValueError, TypeError, KeyError):
        sys.exit("Invalid verifier report")
    if not pdf.startswith(b"%PDF-") or not pdf.endswith(b"%%EOF\n"):
        sys.exit("Invalid PDF")

    output = Path(sys.argv[1])
    output.mkdir(mode=0o700)
    created = []
    try:
        for name, body in (("report.json", lines[0] + b"\n"), ("report.pdf", pdf), ("report.md", md)):
            path = output / name
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created.append(path)
            with os.fdopen(fd, "wb") as stream:
                stream.write(body)
    except BaseException:
        for path in created:
            path.unlink()
        output.rmdir()
        raise


if __name__ == "__main__":
    main()
