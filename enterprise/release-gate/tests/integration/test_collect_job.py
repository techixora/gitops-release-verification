import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit"))
import test_gate

JOB = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
POD = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
MOCK = """#!/usr/bin/env python3
import sys, os, json
f=json.load(open(os.environ["TEST_KUBE_FIXTURE"]))
a=sys.argv[6:]
key=tuple(a[:2])
if key==("get","job"): v=f["job"]
elif key==("get","pods"): v={"items":[f["pod"]]}
elif key==("get","pod"): v=f["pod"]
elif key==("logs","ixora-staging-x"):
    print(f["logs"],end="")
    if f.get("replace_after_logs"):
        f["pod"]["metadata"]["uid"]="cccccccc-cccc-cccc-cccc-cccccccccccc"
        json.dump(f,open(os.environ["TEST_KUBE_FIXTURE"],"w"))
    sys.exit(0)
else: sys.exit(2)
print(json.dumps(v))
"""

class CollectTest(unittest.TestCase):
    def invoke(self, mode="pass"):
        fx=test_gate.GateTest()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        state="Complete"
        code=0
        if mode in ("stale","inconclusive"):
            fx.report["decision"]="fail" if mode=="stale" else "inconclusive"
            state="Failed"
            code=1 if mode=="stale" else 2
        meta=dict(name="ixora-staging", namespace="pilot-staging", uid=JOB)
        pm=dict(name="ixora-staging-x",namespace="pilot-staging",uid=POD,
                ownerReferences=[dict(uid=JOB,kind="Job",name="ixora-staging",controller=True)])
        job=dict(metadata=meta,status=dict(conditions=[dict(type=state,status="True")]))
        pod=dict(metadata=pm,status=dict(containerStatuses=[dict(name="verifier",state=dict(terminated=dict(exitCode=code)))]))
        logs=json.dumps(fx.report)+"\nPDF_BASE64 "+base64.b64encode(fx.pdf).decode()+"\n"
        data=dict(job=job,pod=pod,logs=logs)
        if mode=="wrong-scope": fx.approval["namespace"]="other-staging"
        if mode=="wrong-job": meta["uid"]=POD
        if mode=="wrong-owner": pm["ownerReferences"][0]["uid"]=POD
        if mode=="missing-logs": data["logs"]=""
        if mode=="wrong-exit": pod["status"]["containerStatuses"][0]["state"]["terminated"]["exitCode"]=2
        if mode=="job-not-ready": job["status"]["conditions"]=[]
        if mode=="replace-pod": data["replace_after_logs"]=True
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            exe=d/"kubectl"
            exe.write_text(MOCK)
            exe.chmod(0o700)
            inp=d/"cluster.json"
            inp.write_text(json.dumps(data))
            approval=d/"approval.json"
            approval.write_text(json.dumps(fx.approval))
            reports=d/"reports"
            src = str(Path(__file__).resolve().parents[2] / "runtime" / "src")
            if mode == "unlicensed":
                cmd = [sys.executable, str(Path(src) / "collect_job.py")]
            else:
                # Only mock authorization inside this test subprocess; kubectl and output wiring
                # still run through the normal collector. The unlicensed case uses the real check.
                cmd = [sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv.pop(1));"
                       "import gate,collect_job;gate.permits=lambda namespace,app: "
                       "(namespace,app)==('pilot-staging','addon-staging');"
                       "raise SystemExit(collect_job.main())", src]
            cmd += ["--context","kind-test",
                 "--namespace","pilot-staging","--job","ixora-staging","--uid",JOB,
                 "--approval",str(approval),"--reports",str(reports),"--submitted-at",fx.submitted,
                 "--wait-seconds","0"]
            p=subprocess.run(cmd, capture_output=True,text=True, check=False,
                 env=dict(os.environ,PATH=str(d)+":"+os.environ["PATH"],TEST_KUBE_FIXTURE=str(inp)))
            return p.returncode,json.loads(p.stdout),(reports/"report.json").is_file() and (reports/"report.pdf").is_file()

    def test_pass_preserves_evidence(self):
        rc,result,files=self.invoke()
        self.assertEqual((rc,result["promotion"],files),(0,"allow",True))

    def test_direct_collector_refuses_unlicensed_release(self):
        rc, result, files = self.invoke("unlicensed")
        self.assertEqual((rc, result["code"], files), (1, "license_not_authorized", True))

    def test_direct_collector_rejects_approval_namespace_mismatch(self):
        rc, result, _ = self.invoke("wrong-scope")
        self.assertEqual((rc, result["code"]), (1, "approval_namespace_mismatch"))

    def test_stale_and_inconclusive_preserve_evidence(self):
        for mode,code in (("stale","release_mismatch"),("inconclusive","verification_inconclusive")):
            rc,result,files=self.invoke(mode)
            self.assertEqual((rc,result["code"],files),(1,code,True))

    def test_missing_or_wrong_evidence_holds(self):
        for mode,code in (("wrong-job","job_uid_mismatch"),("wrong-owner","pod_not_owned_by_expected_job"),
                          ("missing-logs","missing_or_oversized_verifier_log"),("wrong-exit","report_disagrees_with_container_exit_code"),
                          ("job-not-ready","job_did_not_finish"),("replace-pod","job_or_pod_changed_during_collection")):
            with self.subTest(mode=mode):
                rc,result,_=self.invoke(mode)
                self.assertEqual((rc,result["code"]),(1,code))
