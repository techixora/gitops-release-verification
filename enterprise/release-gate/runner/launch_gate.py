"""Compiled CI entry point: submit a scoped staging Job and preserve its evidence."""
import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from collect_job import main as collect_main
from license_check import permits

def require(ok):
    if not ok:
        raise ValueError("invalid staging manifest")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("context","namespace","manifest","approval","job","output"):
        p.add_argument(field)
    a=p.parse_args()
    try:
        require(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",a.namespace))
        require(a.namespace not in {"default","kube-system","kube-public","kube-node-lease"})
        require(re.fullmatch(r"ixora-[a-z0-9][a-z0-9-]{0,27}",a.job) and not a.job.endswith("-"))
        out=Path(a.output)
        out.mkdir(mode=0o700)
    except (OSError, ValueError):
        print('{"schema_version":1,"promotion":"hold","code":"invalid_output_or_target"}')
        return 1
    decision=dict(schema_version=1,promotion="hold",code="job_submission_incomplete")
    try:
        manifest=Path(a.manifest)
        approval=Path(a.approval)
        require(manifest.stat().st_size <= 1_048_576 and approval.stat().st_size <= 262_144)
        docs=json.loads(manifest.read_bytes())["items"]
        approve=json.loads(approval.read_bytes())
        require(isinstance(docs,list) and len(docs)==3)
        require([d["kind"] for d in docs]==["ConfigMap","ConfigMap","Job"])
        require([d["apiVersion"] for d in docs]==["v1","v1","batch/v1"])
        require(all(d["metadata"]["namespace"]==a.namespace for d in docs))
        require([d["metadata"]["name"] for d in docs]==[a.job+"-target",a.job+"-approval",a.job])
        require(all(d.get("immutable") is True for d in docs[:2]))
        require(json.loads(docs[1]["data"]["approval.json"])==approve and approve["namespace"]==a.namespace)
        if not permits(a.namespace, approve["app"]):
            decision = dict(schema_version=1, promotion="hold", code="license_not_authorized")
            raise ValueError("license not authorized")
        pod=docs[2]["spec"]["template"]["spec"]
        require(pod["serviceAccountName"]=="release-verifier" and len(pod["containers"])==1)
        require(pod["containers"][0]["name"]=="verifier")
        require(re.search(r"@sha256:[0-9a-f]{64}$",pod["containers"][0]["image"]))
        k=["kubectl","--context",a.context,"--namespace",a.namespace,"--request-timeout=10s","create","-f","-"]
        for config in docs[:2]:
            subprocess.run(k,input=json.dumps(config),text=True,capture_output=True,check=True,timeout=12)
        ts=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        uid=subprocess.run(k+["-o","jsonpath={.metadata.uid}"],input=json.dumps(docs[2]),
                           text=True,capture_output=True,check=True,timeout=12).stdout
        (out/"job-uid.txt").write_text(uid+"\n")
        (out/"job-submitted-at.txt").write_text(ts+"\n")
        sys.argv=["collect_job","--context",a.context,"--namespace",a.namespace,
                  "--job",a.job,"--uid",uid,"--submitted-at",ts,"--approval",a.approval,
                  "--reports",str(out/"reports")]
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            collect_main()
        decision=json.loads(buf.getvalue())
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        pass
    contents=json.dumps(decision,separators=(",",":"))
    (out/"decision.json").write_text(contents+"\n")
    print(contents)
    return 0 if decision["promotion"]=="allow" else 1
