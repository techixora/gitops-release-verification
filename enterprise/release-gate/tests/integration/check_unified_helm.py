"""Check saved receipts from a disposable unified Helm qualification run."""
import argparse
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_community_render_parity(before, after):
    """T40: Community default renders identically to the baseline."""
    baseline = before.read_bytes()
    require(bool(baseline) and baseline == after.read_bytes(), "Community render changed")


def check_in_place_upgrade(before, after, original_uid, upgraded_uid):
    """T41: The original Community Job and manifest survive the upgrade."""
    check_community_render_parity(before, after)
    require(bool(original_uid.strip()) and original_uid.strip() == upgraded_uid.strip(),
            "Community Job identity changed")


def check_missing_license_preflight(log, exit_code):
    """T42: The exact candidate denies the missing license at Helm preflight."""
    expected = "Enterprise license is missing, invalid, expired, or not scoped to this app"
    require(exit_code != 0 and expected in log.read_text().splitlines(),
            "Expected missing-license preflight denial")


def check_valid_license_preflight(log, exit_code):
    """T43: The test-key build accepts a valid scoped license at Helm preflight."""
    require(exit_code == 0 and "Enterprise license preflight passed" in log.read_text().splitlines(),
            "Expected valid-license preflight acceptance")


def check_promotion_without_license(decision, exit_code, verifier_job_present):
    """T44: Missing license holds promotion before any verifier Job starts."""
    receipt = json.loads(decision.read_text())
    require(exit_code == 1 and receipt.get("promotion") == "hold"
            and receipt.get("code") == "license_not_authorized" and not verifier_job_present,
            "Expected license hold without a verifier Job")


def check_promotion_with_license(decision, exit_code, job_uid, report_json, report_pdf):
    """T45: Valid license and matching live evidence allow promotion."""
    receipt = json.loads(decision.read_text())
    require(exit_code == 0 and receipt.get("promotion") == "allow"
            and receipt.get("code") == "approved_release_verified"
            and receipt.get("verifier_decision") == "pass"
            and bool(job_uid.strip()) and receipt.get("job_uid") == job_uid.strip(),
            "Expected approved-release allow for the observed Job")
    require(isinstance(json.loads(report_json.read_text()), dict), "Invalid JSON report")
    with report_pdf.open("rb") as pdf:
        require(pdf.read(5) == b"%PDF-", "Invalid PDF report")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="case", required=True)
    for name in ("render-parity", "upgrade"):
        case = subs.add_parser(name)
        case.add_argument("before", type=Path)
        case.add_argument("after", type=Path)
        if name == "upgrade":
            case.add_argument("--before-uid", required=True)
            case.add_argument("--after-uid", required=True)
    for name in ("no-license-preflight", "valid-license-preflight"):
        case = subs.add_parser(name)
        case.add_argument("log", type=Path)
        case.add_argument("--exit-code", type=int, required=True)
    case = subs.add_parser("no-license-promotion")
    case.add_argument("decision", type=Path)
    case.add_argument("--exit-code", type=int, required=True)
    case.add_argument("--verifier-job", choices=("present", "absent"), required=True)
    case = subs.add_parser("valid-license-promotion")
    case.add_argument("decision", type=Path)
    case.add_argument("--exit-code", type=int, required=True)
    case.add_argument("--job-uid", required=True)
    case.add_argument("--report-json", type=Path, required=True)
    case.add_argument("--report-pdf", type=Path, required=True)
    a = p.parse_args()
    try:
        if a.case == "render-parity":
            check_community_render_parity(a.before, a.after)
        elif a.case == "upgrade":
            check_in_place_upgrade(a.before, a.after, a.before_uid, a.after_uid)
        elif a.case == "no-license-preflight":
            check_missing_license_preflight(a.log, a.exit_code)
        elif a.case == "valid-license-preflight":
            check_valid_license_preflight(a.log, a.exit_code)
        elif a.case == "no-license-promotion":
            check_promotion_without_license(a.decision, a.exit_code, a.verifier_job == "present")
        else:
            check_promotion_with_license(a.decision, a.exit_code, a.job_uid, a.report_json, a.report_pdf)
    except (OSError, ValueError) as exc:
        p.exit(1, f"{a.case}: {exc}\n")
    print(f"{a.case}: passed")


if __name__ == "__main__":
    main()
