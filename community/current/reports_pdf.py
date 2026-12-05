"""Render the one-page PDF summary for a Community verification result."""
from pathlib import Path
from textwrap import wrap


from community_report_note import TRIAL_TITLE, TRIAL_DESCRIPTION, TRIAL_LABEL, TRIAL_URL


def pdf_string(text):
    """Encode a literal string for the standard WinAnsi PDF fonts."""
    text = " ".join(text.splitlines())
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def stream(data, attributes=b""):
    return (b"<< " + attributes + b" /Length %d >>\nstream\n" % len(data)
            + data + b"\nendstream")


def make_pdf(report):
    """Build the PDF from the same evidence record written as report.json."""
    ink = "0.07 0.12 0.20"
    muted = "0.26 0.32 0.39"
    accent = "0.02 0.29 0.47"
    verdict = report["decision"]
    verdict_color = {"pass": "0.02 0.37 0.24", "fail": "0.60 0.13 0.15",
                     "inconclusive": "0.47 0.30 0.03"}[verdict]
    content = []

    def text(x, y, size, value, *, bold=False, color=ink):
        font = "Bold" if bold else "Regular"
        content.append(f"BT /{font} {size} Tf {color} rg {x} {y} Td ({pdf_string(value)}) Tj ET")

    def rule(y):
        content.append(f"0.84 0.87 0.90 RG 0.75 w 48 {y} m 564 {y} l S")

    content.append("q 40 0 0 40 48 707 cm /Logo Do Q")
    text(100, 735, 10, "Tech Ixora", bold=True, color=muted)
    text(100, 711, 20, "GitOps Release Verification", bold=True)
    text(48, 675, 12, "Community Edition", color=muted)
    rule(659)

    text(48, 610, 28, "Outcome: " + verdict.upper(), bold=True, color=verdict_color)
    y = 582
    for line in wrap(report["reason"], width=80):
        text(48, y, 12, line)
        y -= 17

    y -= 28
    text(48, y, 15, "Verification checks", bold=True)
    checks = report["checks"]
    samples = report.get("samples", [])
    rows = [
        ("Registry", checks["registry"]),
        ("Declared deployment and owned pods", ", ".join(s["verdict"] for s in samples)),
        ("Fresh application responses", ", ".join(checks["app_response"])),
    ]
    for label, value in rows:
        y -= 22
        text(48, y, 11, label)
        for line in wrap(value or "not verified", width=38):
            text(318, y, 11, line, bold=True)
            y -= 15
        rule(y + 3)

    y -= 38
    text(48, y, 15, "Observation window", bold=True)
    text(48, y - 29, 11, "Started (UTC)", color=muted)
    text(180, y - 29, 11, report["started_at"])
    text(48, y - 51, 11, "Finished (UTC)", color=muted)
    text(180, y - 51, 11, report["finished_at"])
    text(48, y - 93, 11, "Scope: one non-production application. Verification was read-only.")
    text(48, y - 112, 11, "See report.json for the observation details.", color=muted)

    rule(133)
    text(48, 105, 12, TRIAL_TITLE, bold=True)
    text(48, 85, 10, TRIAL_DESCRIPTION)
    text(48, 62, 11, TRIAL_LABEL, bold=True, color=accent)
    page_data = "\n".join(content).encode("cp1252", "replace")
    logo = Path(__file__).with_name("tech-ixora-mark.jpg").read_bytes()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << "
         b"/Font << /Regular 4 0 R /Bold 5 0 R >> /XObject << /Logo 6 0 R >> >> "
         b"/Contents 7 0 R /Annots [8 0 R] >>"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        stream(logo, b"/Type /XObject /Subtype /Image /Width 180 /Height 180 "
               b"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode"),
        stream(page_data),
        (f"<< /Type /Annot /Subtype /Link /Rect [48 59 293 74] /Border [0 0 0] "
         f"/A << /S /URI /URI ({pdf_string(TRIAL_URL)}) >> >>").encode("ascii"),
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref = len(output)
    size = len(objects) + 1
    output.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(f"trailer\n<< /Root 1 0 R /Size {size} >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(output)
