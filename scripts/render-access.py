#!/usr/bin/env python3
"""Render the install-time, read-only permissions for one selected staging app."""
import argparse, json, re
p=argparse.ArgumentParser()
p.add_argument("--target",required=True); a=p.parse_args()
with open(a.target) as f: t=json.load(f)
def name(s):
    if not isinstance(s,str) or len(s)>253 or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[a-z0-9]|[a-z0-9]", s): raise ValueError("invalid Kubernetes name")
    return s
ns, ans, app, dep=map(name,(t["namespace"],t["app_namespace"],t["app"],t["deployment"]))
if ns in {"default","kube-system","kube-public","kube-node-lease"} or ns==ans: p.error("a dedicated workload namespace separate from the Argo namespace is required")
nodes=sorted({name(v) for v in t["nodes"]})
if not nodes or len(nodes)>250: p.error("specify 1–250 exact node names")
sa="release-verifier"; rb=f"ixora-verifier-{ns}"
subject={"kind":"ServiceAccount","name":sa,"namespace":ns}
def obj(v,k,n,namespace=None,**extra):
    md={"name":n}
    if namespace: md["namespace"]=namespace
    return {"apiVersion":v,"kind":k,"metadata":md,**extra}
def rule(g,r,verbs,rs=None):
    d={"apiGroups":[g],"resources":[r],"verbs":verbs}
    if rs: d["resourceNames"]=rs
    return d
v="rbac.authorization.k8s.io/v1"
def pair(n,namespace,rules):
    k="Role" if namespace else "ClusterRole"
    return [obj(v,k,n,namespace,rules=rules),obj(v,k+"Binding",n,namespace,subjects=[subject],roleRef={"apiGroup":"rbac.authorization.k8s.io","kind":k,"name":n})]
out=[obj("v1","ServiceAccount",sa,ns,automountServiceAccountToken=False)]
out+=pair(rb+"-workload",ns,[rule("apps","deployments",["get"],[dep]),rule("apps","replicasets",["list"]),rule("","pods",["list"])])
out+=pair(rb+"-argocd",ans,[rule("argoproj.io","applications",["get"],[app])])
out+=pair(rb+"-nodes",None,[rule("","nodes",["get"],nodes)])
print(json.dumps({"apiVersion":"v1","kind":"List","items":out},indent=2))
