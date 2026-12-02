#!/usr/bin/env python3
"""Render two immutable inputs and one scoped Community verification Job."""
import argparse
import json
import re
from pathlib import Path

def read(path):
    with open(path, "rb") as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:
        raise ValueError("configuration exceeds 256 KiB")
    return json.loads(raw)

def render(target, approval, image, run, trust_configmap=None):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,27}", run) or run.endswith("-"):
        raise ValueError("run must be a short DNS label")
    if not re.fullmatch(r"[a-z0-9.-]+(?::[0-9]+)?/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("verifier image must be pinned by digest")
    ns = target["namespace"]
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", ns):
        raise ValueError("invalid staging namespace")
    if ns in ("default", "kube-system", "kube-public", "kube-node-lease"):
        raise ValueError("use a dedicated staging namespace")
    for k in ("app_namespace","app","namespace","deployment","container","repository"):
        if target[k] != approval[k]:
            raise ValueError("approval outside target")
    metadata = {"namespace": ns, "labels":{"app.kubernetes.io/name":"ixora-release-verifier","techixora.com/run":run}}
    resources, projections = [], []
    for stem, doc in (("target",target),("approval",approval)):
        name, filename = f"ixora-{run}-{stem}", stem+".json"
        resources.append({"apiVersion":"v1","kind":"ConfigMap","metadata":dict(metadata,name=name),
                          "immutable":True,"data":{filename:json.dumps(doc,separators=(",",":"))}})
        projections.append({"configMap":{"name":name,"items":[{"key":filename,"path":filename}]}})
    resources.append({"apiVersion":"batch/v1","kind":"Job","metadata":dict(metadata,name="ixora-"+run),"spec":{
        "backoffLimit":0,"activeDeadlineSeconds":120,"ttlSecondsAfterFinished":3600,"template":{
        "metadata":{"labels":metadata["labels"]},"spec":{
            "serviceAccountName":"release-verifier","automountServiceAccountToken":True,"restartPolicy":"Never",
            "securityContext":{"runAsNonRoot":True,"runAsUser":65532,"runAsGroup":65532,
                               "seccompProfile":{"type":"RuntimeDefault"}},
            "containers":[{"name":"verifier","image":image,"args":["--target","/inputs/target.json","--approval","/inputs/approval.json"],
                "securityContext":{"readOnlyRootFilesystem":True,"allowPrivilegeEscalation":False,"capabilities":{"drop":["ALL"]}},
                "resources":{"requests":{"cpu":"100m","memory":"64Mi"},"limits":{"cpu":"500m","memory":"128Mi"}},
                "volumeMounts":[{"name":"inputs","mountPath":"/inputs","readOnly":True}]}],
            "volumes":[{"name":"inputs","projected":{"sources":projections}}]
        }}}})
    pod = resources[-1]["spec"]["template"]["spec"]
    pod["nodeSelector"] = {"kubernetes.io/os": "linux", "kubernetes.io/arch": "amd64"}
    trust_paths = {target.get(k) for k in ("registry_ca_file", "app_ca_file")} - {None}
    if trust_paths and (trust_paths != {"/trust/ca.crt"} or not trust_configmap):
        raise ValueError("custom trust requires /trust/ca.crt and --trust-configmap")
    if trust_configmap:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?", trust_configmap):
            raise ValueError("invalid trust ConfigMap name")
        pod["volumes"].append({"name":"user-trust","configMap":{"name":trust_configmap,"items":[{"key":"ca.crt","path":"ca.crt"}]}})
        pod["containers"][0]["volumeMounts"].append({"name":"user-trust","mountPath":"/trust","readOnly":True})
    return {"apiVersion":"v1","kind":"List","items":resources}

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",required=True,type=Path)
    p.add_argument("--approval",required=True,type=Path)
    p.add_argument("--image",required=True)
    p.add_argument("--run",required=True)
    p.add_argument("--trust-configmap")
    a=p.parse_args()
    try:
        print(json.dumps(render(read(a.target),read(a.approval),a.image,a.run,a.trust_configmap),indent=2))
    except (ValueError,KeyError,OSError,TypeError):
        p.exit(2,"Invalid or unreadable run configuration\n")
