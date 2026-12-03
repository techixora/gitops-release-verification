#!/usr/bin/env python3
"""Tech Ixora Community Edition: one on-demand staging release verification."""
import argparse
import base64
import hashlib
import http.client
import json
import re
import ssl
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from collect import Api, LIMIT, load, now, snapshot
from verify import assess, digest, utc

ACCEPT = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])
REPOSITORY = re.compile(r"[a-z0-9.-]+(?::[0-9]{1,5})?(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+")
MARKER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}")
SA = Path("/var/run/secrets/kubernetes.io/serviceaccount")

def read_https(url, headers, ca=None, limit=LIMIT):
    u = urlsplit(url)
    if (u.scheme != "https" or not u.hostname or u.username is not None or
            u.password is not None or u.fragment or re.search(r"[\s\\]", url)):
        raise ValueError("trusted HTTPS endpoint required")
    c = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=5,
                                    context=ssl.create_default_context(cafile=ca))
    try:
        c.request("GET", urlunsplit(("", "", u.path or "/", u.query, "")), headers=headers)
        resp = c.getresponse()
        if resp.status != 200:
            raise ValueError("HTTP " + str(resp.status))
        body = resp.read(limit + 1)
        if len(body) > limit:
            raise ValueError("oversize response")
        return body
    finally:
        c.close()

def manifest(repo, expected, ca=None):
    digest(expected)
    if not REPOSITORY.fullmatch(repo):
        raise ValueError("fully qualified OCI repository required")
    host, path = repo.split("/", 1)
    if "." not in host and ":" not in host:
        raise ValueError("registry hostname required")
    body = read_https(f"https://{host}/v2/{path}/manifests/{expected}",
                      {"Accept": ACCEPT, "Cache-Control": "no-cache"}, ca)
    if "sha256:" + hashlib.sha256(body).hexdigest() != expected:
        raise ValueError("registry digest does not match content")
    return json.loads(body)

def registry_check(a, ca=None):
    idx = manifest(a["repository"], a["index"], ca)
    if idx["schemaVersion"] != 2:
        raise ValueError("unsupported index")
    for platform, entry in a["platforms"].items():
        os, arch = platform.split("/")
        choices = [d["digest"] for d in idx["manifests"] if
                   d.get("platform", {}).get("os") == os and
                   d.get("platform", {}).get("architecture") == arch]
        if choices != [entry["manifest"]]:
            raise ValueError("platform manifest not uniquely bound by approved index")
        child = manifest(a["repository"], entry["manifest"], ca)
        if child["schemaVersion"] != 2 or child["config"]["digest"] != entry["config"]:
            raise ValueError("config digest differs from approved platform manifest")

def marker_check(endpoint, expected, ca=None):
    if type(expected) is not str or not MARKER.fullmatch(expected):
        raise ValueError("invalid approved release marker")
    u = urlsplit(endpoint)
    if u.query:
        raise ValueError("app endpoint must not include a query string")
    url = urlunsplit(u._replace(query="ixora_verify=" + uuid.uuid4().hex))
    b = read_https(url, {"Accept": "application/json", "Cache-Control": "no-cache, no-store"}, ca, 16384)
    observed = json.loads(b)["release_id"]
    if type(observed) is not str or not MARKER.fullmatch(observed):
        raise ValueError("invalid application release marker")
    return observed == expected

def sanitize(r):
    for s in r["samples"]:
        for k in ("workload_uid", "app_uid"):
            s.pop(k, None)
        s["reasons"] = [re.sub(r"pod \S+ ", "pod ", x) for x in s["reasons"]]
        for p in s["pods"]:
            p.pop("pod_uid", None)
            p["runtime_image_id"] = p["runtime_image_id"].split("@")[-1].split("://")[-1]

def run(t, a, token, ca, *, observe=snapshot, registry=registry_check,
        service=marker_check, sleeper=time.sleep, clock=now, api_factory=Api):
    out = {"schema_version": 1, "started_at": clock(),
           "decision": "inconclusive", "checks": {"registry": "not verified", "app_response": []}}
    phase = "configuration"
    try:
        for k in ("app_namespace","app","namespace","deployment","container","repository"):
            if t[k] != a[k]:
                raise ValueError("approval outside target")
        if not utc(a["after"]) <= utc(out["started_at"]) < utc(a["deadline"]):
            raise ValueError("approval is stale or not active")
        assess({"approval": a, "samples": [], "capture_ended_at": out["started_at"]})
        phase = "registry"
        registry(a, t.get("registry_ca_file"))
        out["checks"]["registry"] = "match"
        phase = "Kubernetes and application observation"
        api = api_factory(t, token, ca)
        samples = []
        for i in range(2):
            if i:
                sleeper(5.2)
            samples.append(observe(api))
            try:
                state = "match" if service(t["release_marker_url"], a["release_marker"],
                                           t.get("app_ca_file")) else "mismatch"
            except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException):
                state = "unavailable"
            out["checks"]["app_response"].append(state)
        capture_ended_at = clock()
        r = assess({"approval": a, "samples": samples, "capture_ended_at": capture_ended_at})
        sanitize(r)
        observed = out["checks"]["app_response"]
        out.update(r)
        if utc(capture_ended_at) > utc(a["deadline"]):
            out.update(decision="inconclusive", reason="observation exceeded approved verification window")
        elif r["decision"] == "pass":
            if observed == ["mismatch","mismatch"]:
                out.update(decision="fail", reason="both fresh app responses identified a different build")
            elif observed != ["match","match"]:
                out.update(decision="inconclusive", reason="two consistent fresh app responses were not available")
    except (ValueError, KeyError, TypeError, OSError, AttributeError, RuntimeError,
            OverflowError, http.client.HTTPException):
        out["reason"] = phase + " could not be verified"
    out["finished_at"] = clock()
    return out

def make_pdf(r):
    checks = r["checks"]
    samples = r.get("samples", [])
    lines = [
        "Tech Ixora GitOps Release Verification", "Community Edition",
        "Outcome: " + r["decision"].upper(), r["reason"],
        "Started (UTC): " + r["started_at"], "Finished (UTC): " + r["finished_at"],
        "Registry: " + checks["registry"],
        "Declared deployment and owned pods: " + (", ".join(s["verdict"] for s in samples) or "not verified"),
        "Fresh application responses: " + (", ".join(checks["app_response"]) or "not verified"),
        "See the separate JSON file for observation details.",
        "Scope: one non-production application. Verification was read-only.",
    ]
    def esc(s):
        return s.replace(chr(92), chr(92)*2).replace("(", chr(92)+"(").replace(")", chr(92)+")")
    stream = ("BT /F1 11 Tf 55 740 Td 20 TL " + " T* ".join(f"({esc(s)}) Tj" for s in lines) +
              " ET\n").encode("ascii", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
    ]
    b = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(b))
        b += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(b)
    b += b"xref\n0 6\n0000000000 65535 f \n"
    b += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return b + f"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF\n".encode()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target", required=True)
    p.add_argument("--approval", required=True)
    p.add_argument("--token-file", default=str(SA/"token"))
    p.add_argument("--ca-file", default=str(SA/"ca.crt"))
    args = p.parse_args()
    try:
        t, a = load(args.target), load(args.approval)
        r = run(t, a, args.token_file, args.ca_file)
    except (OSError, ValueError, TypeError, KeyError):
        stamp = now()
        r = {"schema_version": 1, "started_at": stamp, "finished_at": stamp,
             "decision": "inconclusive", "reason": "configuration could not be loaded",
             "checks": {"registry": "not verified", "app_response": []}}
    print(json.dumps(r, sort_keys=True, separators=(",",":")), flush=True)
    print("PDF_BASE64 " + base64.b64encode(make_pdf(r)).decode(), flush=True)
    return {"pass": 0, "fail": 1, "inconclusive": 2}[r["decision"]]

if __name__ == "__main__":
    raise SystemExit(main())
