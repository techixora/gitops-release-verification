#!/usr/bin/env bash
# Trusted CI entry point; invoke only after the expected Argo CD staging sync.
set -euo pipefail
umask 077
if (( $# != 6 )); then
 echo 'Usage: ci_gate_step.sh CONTEXT NAMESPACE RENDERED_JOB_LIST APPROVAL JOB_NAME OUTPUT_DIR' >&2
 exit 2
fi
ctx=$1 ns=$2 manifest=$3 approval=$4 job=$5 out=$6
tool=$(cd -- "$(dirname -- "$0")" && pwd)
[[ "$ns" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ && "$job" =~ ^ixora-[a-z0-9][a-z0-9-]{0,27}$ ]]
case "$ns" in default|kube-system|kube-public|kube-node-lease) exit 2;; esac
mkdir -- "$out"
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
committed=false
hold() {
 if ! $committed; then printf '{"schema_version":1,"promotion":"hold","code":"job_submission_incomplete"}\n' > "$out/decision.json"; fi
}
trap hold ERR
python3 - "$manifest" "$approval" "$ns" "$job" "$temp" <<'PY'
import json, re, sys
from pathlib import Path
mf,ap,ns,job,tmp=sys.argv[1:]
docs=json.loads(Path(mf).read_bytes())["items"]
approve=json.loads(Path(ap).read_bytes())
assert len(docs)==3 and [d["kind"] for d in docs]==["ConfigMap","ConfigMap","Job"]
assert all(d["metadata"]["namespace"]==ns for d in docs)
assert [d["metadata"]["name"] for d in docs]==[job+"-target",job+"-approval",job]
assert all(d.get("immutable") is True for d in docs[:2])
assert json.loads(docs[1]["data"]["approval.json"])==approve
assert approve["namespace"]==ns
pod=docs[2]["spec"]["template"]["spec"]
assert pod["serviceAccountName"]=="release-verifier" and len(pod["containers"])==1
assert pod["containers"][0]["name"]=="verifier" and re.search(r"@sha256:[0-9a-f]{64}$",pod["containers"][0]["image"])
for name,doc in zip(("target","approval","job"),docs):
    (Path(tmp)/(name+".json")).write_text(json.dumps(doc))
PY
k=(kubectl --context "$ctx" --namespace "$ns" --request-timeout=10s)
"${k[@]}" create -f "$temp/target.json" -f "$temp/approval.json" >&2
submitted=$(python3 -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat().replace("+00:00","Z"))')
uid=$("${k[@]}" create -f "$temp/job.json" -o 'jsonpath={.metadata.uid}')
printf '%s\n' "$uid" > "$out/job-uid.txt"
printf '%s\n' "$submitted" > "$out/job-submitted-at.txt"
rc=0
python3 -B "$tool/collect_job.py" --context "$ctx" --namespace "$ns" --job "$job" \
 --uid "$uid" --submitted-at "$submitted" --approval "$approval" --reports "$out/reports" > "$out/decision.json" || rc=$?
committed=true
cat "$out/decision.json"
exit "$rc"
