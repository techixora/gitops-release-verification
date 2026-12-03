"""Offline verifier for a signed Release Gate trial license."""
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import tempfile

PUBLIC_KEY = Path("/opt/ixora/license-public.pem")
LICENSE_FILE = Path("/run/secrets/ixora-license.json")

def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate field")
        out[key] = value
    return out

def _time(value):
    result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return result.replace(tzinfo=timezone.utc)

def permits(namespace, app, *, license_file=LICENSE_FILE, public_key=PUBLIC_KEY, now=None):
    """Fail closed. The public key must come from the official image."""
    try:
        with license_file.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            return False
        envelope = json.loads(raw, object_pairs_hook=_object)
        if set(envelope) != {"payload", "signature"}:
            return False
        payload = base64.b64decode(envelope["payload"], validate=True)
        signature = base64.b64decode(envelope["signature"], validate=True)
        if not 0 < len(payload) <= 4096 or len(signature) != 64:
            return False
        data = json.loads(payload, object_pairs_hook=_object)
        if set(data) != {"version", "product", "feature", "namespace", "app", "not_before", "expires"}:
            return False
        if (type(data["version"]) is not int or data["version"] != 1
                or data["product"] != "gitops-release-verification"
                or data["feature"] != "release-gate"
                or not namespace or not app
                or data["namespace"] != namespace or data["app"] != app):
            return False
        current = now if now is not None else datetime.now(timezone.utc)
        if not _time(data["not_before"]) <= current < _time(data["expires"]):
            return False
        with tempfile.TemporaryDirectory(prefix="ixora-license-") as directory:
            message = Path(directory) / "payload"
            proof = Path(directory) / "signature"
            message.write_bytes(payload)
            proof.write_bytes(signature)
            checked = subprocess.run(
                ["/usr/bin/openssl", "pkeyutl", "-verify", "-pubin", "-inkey",
                 str(public_key), "-rawin", "-in", str(message), "-sigfile", str(proof)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, check=False,
            )
        return checked.returncode == 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return False
