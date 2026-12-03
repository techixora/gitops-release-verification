#!/usr/bin/env python3
"""Turn a single verifier Job's logs into distinct JSON and PDF files."""
import base64
import json
import os
import sys
from pathlib import Path

data = sys.stdin.buffer.read(2_000_001)
if len(data) > 2_000_000:
    sys.exit("Verifier log exceeded size limit")
lines = data.splitlines()
if len(lines) != 2 or not lines[1].startswith(b"PDF_BASE64 "):
    sys.exit("Expected one complete verifier log with JSON and PDF")
doc = json.loads(lines[0])
if (not isinstance(doc, dict) or doc.get("schema_version") != 1 or
        doc.get("decision") not in ("pass", "fail", "inconclusive")):
    sys.exit("Unknown report format")
pdf = base64.b64decode(lines[1][11:], validate=True)
if not pdf.startswith(b"%PDF-") or not pdf.endswith(b"%%EOF\n"):
    sys.exit("Invalid PDF")
output = Path(sys.argv[1])
output.mkdir(mode=0o700)
for name, body in (("report.json", lines[0]+b"\n"), ("report.pdf", pdf)):
    fd = os.open(output/name, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(body)
