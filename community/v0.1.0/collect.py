#!/usr/bin/env python3
"""Read-only Argo CD and Kubernetes collection for an approved staging target."""
import argparse
import datetime
import http.client
import json
import re
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from verify import assess, utc

LIMIT = 2_000_000
NAME = re.compile(r"[a-z0-9][a-z0-9.-]{0,252}")
MAX_NODES = 80

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

def load(path):
    with open(path, "rb") as stream:
        data = stream.read(LIMIT+1)
    if len(data)>LIMIT:
        raise ValueError("oversize input")
    return json.loads(data)

def name(x):
    if not isinstance(x,str) or not NAME.fullmatch(x) or x.endswith(".") or ".." in x:
        raise ValueError("invalid resource name")
    return x

class Api:
    def __init__(self, config, token_file, ca_file):
        endpoint = urlsplit(config["server"])
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or
            endpoint.password or endpoint.path not in ("", "/") or endpoint.query or endpoint.fragment):
            raise ValueError("HTTPS origin required")
        self.host, self.port = endpoint.hostname, endpoint.port or 443
        self.ssl = ssl.create_default_context(cafile=ca_file)
        self.token = Path(token_file).read_text().strip()
        if not re.fullmatch(r"[A-Za-z0-9._~-]{20,8192}", self.token):
            raise ValueError("invalid bearer")
        app_ns, ns = name(config["app_namespace"]), name(config["namespace"])
        base = f"/apis/apps/v1/namespaces/{ns}"
        self.paths = {
            "app": f"/apis/argoproj.io/v1alpha1/namespaces/{app_ns}/applications/{name(config['app'])}",
            "deploy": base + f"/deployments/{name(config['deployment'])}",
            "rs": base + "/replicasets",
            "pods": f"/api/v1/namespaces/{ns}/pods",
        }
        raw_nodes = config["nodes"]
        if not isinstance(raw_nodes,list) or not 1 <= len(raw_nodes) <= MAX_NODES:
            raise ValueError("node allowlist required")
        for node in raw_nodes:
            self.paths["node:"+name(node)] = "/api/v1/nodes/" + node

    def get(self, key, listing=False):
        q = {"limit": 100} if listing else {}
        items = []
        for _ in range(20):
            conn = http.client.HTTPSConnection(self.host,self.port,context=self.ssl,timeout=4)
            try:
                conn.request("GET", self.paths[key] + ("?" + urlencode(q) if q else ""),
                             headers={"Authorization":"Bearer "+self.token,"Accept":"application/json"})
                resp = conn.getresponse()
                if resp.status != 200:
                    raise ValueError(f"{key} returned HTTP {resp.status}")
                raw = resp.read(LIMIT+1)
                if len(raw)>LIMIT:
                    raise ValueError("oversize API result")
                result = json.loads(raw)
            finally:
                conn.close()
            if not listing:
                return result
            items.extend(result["items"])
            continuation = result["metadata"].get("continue")
            if not continuation:
                return items
            q["continue"] = continuation
        raise ValueError("pagination exceeded")

def controller(obj, kind):
    keys = [x["uid"] for x in obj["metadata"].get("ownerReferences", [])
            if x.get("controller") is True and x.get("kind") == kind]
    return keys[0] if len(keys)==1 else None

def snapshot(api):
    app, dep = api.get("app"), api.get("deploy")
    rs = {o["metadata"]["uid"]: dep["metadata"]["uid"] for o in api.get("rs",True)
          if controller(o,"Deployment")==dep["metadata"]["uid"]}
    nodes, pods = {}, []
    for p in api.get("pods", True):
        if controller(p,"ReplicaSet") not in rs:
            continue
        node = p["spec"].get("nodeName")
        if node not in nodes:
            if "node:"+str(node) not in api.paths:
                raise ValueError("owned pod node not allowlisted")
            o = api.get("node:"+node)
            if o["metadata"]["name"] != node:
                raise ValueError("unexpected node identity")
            ni=o["status"]["nodeInfo"]
            nodes[node] = ni["operatingSystem"]+"/"+ni["architecture"]
        p["node_platform"] = nodes[node]
        pods.append(p)
    # Bound race exposure: reject if target objects changed during the capture.
    for key,obj in (("app",app),("deploy",dep)):
        a,b = obj["metadata"], api.get(key)["metadata"]
        if (a["uid"],a["resourceVersion"]) != (b["uid"],b["resourceVersion"]):
            raise RuntimeError("target changed during capture")
    return {"observed_at":now(),"application":app,"deployment":dep,"replica_sets":rs,"pods":pods}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",required=True); p.add_argument("--approval",required=True)
    p.add_argument("--token-file",required=True); p.add_argument("--ca-file",required=True)
    p.add_argument("--preflight",action="store_true")
    v=p.parse_args()
    try:
        t,a=load(v.target),load(v.approval)
        for k in ("app","app_namespace","deployment","namespace","container","repository"):
            if a[k]!=t[k]: raise ValueError("approval outside target allowlist")
        assess({"approval":a,"samples":[],"capture_ended_at":now()})
        api=Api(t,v.token_file,v.ca_file)
        if v.preflight:
            # Check each explicitly allowed Node even if not currently scheduled.
            for k in api.paths:
                if k.startswith("node:"): api.get(k)
            snapshot(api)
            out={"decision":"preflight_ok","reason":"read permissions and target identity checked; release not verified"}
        else:
            samples=[]; begin=time.monotonic()
            for i in range(2):
                if i: time.sleep(max(0, 5.2-(time.monotonic()-begin)))
                samples.append(snapshot(api))
                if not i: begin=time.monotonic()
            out=assess({"approval":a,"samples":samples,"capture_ended_at":now()})
            # Remove customer pod identifiers and repository prefixes from emitted report.
            for sample in out["samples"]:
                sample.pop("workload_uid",None); sample.pop("app_uid",None)
                sample["reasons"]=[re.sub(r"pod \S+ ", "pod ", x) for x in sample["reasons"]]
                for pod in sample["pods"]:
                    pod.pop("pod_uid",None)
                    pod["runtime_image_id"]=pod["runtime_image_id"].split("@")[-1].split("://")[-1]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, http.client.HTTPException) as exc:
        out={"decision":"inconclusive","reason":"capture or policy not usable ("+type(exc).__name__+")"}
    print(json.dumps(out, sort_keys=True))
    return {"pass":0,"preflight_ok":0,"fail":1,"inconclusive":2}[out["decision"]]

if __name__=="__main__":
    raise SystemExit(main())
