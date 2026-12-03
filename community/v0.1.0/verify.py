#!/usr/bin/env python3
"""Private, offline fixture model for one Argo CD Application/Deployment/container."""
import argparse
import datetime as dt
import json
import re
import sys

SHA = re.compile(r"sha256:[0-9a-f]{64}")
GIT = re.compile(r"[0-9a-f]{40}")


def digest(x):
    if not isinstance(x, str) or not SHA.fullmatch(x):
        raise ValueError("invalid digest")
    return x


def utc(x):
    if not isinstance(x, str) or not x.endswith("Z"):
        raise ValueError("sample and policy timestamps must be UTC with Z")
    return dt.datetime.fromisoformat(x[:-1] + "+00:00")


def sample(a, s, observed):
    app, dep, pods = s["application"], s["deployment"], s["pods"]
    am, dm = app["metadata"], dep["metadata"]
    if (am["name"], am["namespace"], dm["name"], dm["namespace"]) != (
        a["app"], a["app_namespace"], a["deployment"], a["namespace"]
    ):
        raise ValueError("unexpected target identity")
    status = app["status"]
    if utc(status["reconciledAt"]) < utc(a["after"]) or utc(status["reconciledAt"]) > observed:
        return "inconclusive", ["no post-approval reconciliation observed"], []
    if status["health"]["status"] != "Healthy" or status["sync"]["status"] != "Synced":
        return "inconclusive", ["Argo not Healthy and Synced"], []
    sync_rev = status["sync"]["revision"]
    if not isinstance(sync_rev, str) or not GIT.fullmatch(sync_rev):
        raise ValueError("invalid observed source revision")
    issues = []
    if sync_rev != a["revision"]:
        issues.append("application source revision differs")
    for key, expected in a["annotations"].items():
        actual = am.get("annotations", {}).get(key)
        if actual is None:
            return "inconclusive", ["source annotation missing: " + key], []
        if actual != expected:
            issues.append("source annotation differs: " + key)
    spec, dstatus = dep["spec"], dep["status"]
    n = a["replicas"]
    if dstatus["observedGeneration"] != dm["generation"] or any(
        dstatus.get(key) != n for key in ("replicas", "updatedReplicas", "readyReplicas", "availableReplicas")
    ):
        return "inconclusive", ["deployment generation or replica counts not settled"], []
    if spec["replicas"] != n:
        issues.append("declared replica count differs")
    containers = [x for x in spec["template"]["spec"]["containers"] if x["name"] == a["container"]]
    if len(containers) != 1:
        return "inconclusive", ["approved workload container not uniquely identified"], []
    approved_ref = a["repository"] + "@" + a.get("deployment_digest", a["index"])
    if containers[0]["image"] != approved_ref:
        issues.append("desired image reference differs")
    owners = s["replica_sets"]
    active = []
    evidence = []
    for p in pods:
        pm = p["metadata"]
        controller = [x for x in pm.get("ownerReferences", []) if x.get("controller") is True]
        if len(controller) != 1 or controller[0]["kind"] != "ReplicaSet":
            continue
        rs = controller[0]["uid"]
        if owners.get(rs) != dm["uid"]:
            continue
        if pm.get("namespace") != a["namespace"]:
            raise ValueError("owned pod outside approved namespace")
        if pm.get("deletionTimestamp"):
            return "inconclusive", ["deployment-owned pod terminating"], []
        active.append(pm["uid"])
        ps = p["status"]
        states = [v for v in ps["containerStatuses"] if v["name"] == a["container"]]
        if (ps["phase"] != "Running" or not any(c.get("type") == "Ready" and c.get("status") == "True" for c in ps["conditions"])
                or len(states) != 1 or states[0].get("ready") is not True):
            return "inconclusive", ["owned pod or target container not ready"], []
        platform = p["node_platform"]
        if platform not in a["platforms"]:
            return "inconclusive", ["no trusted binding for observed platform"], []
        image_id = states[0].get("imageID", "")
        pattern = r"(?:(?:docker-pullable|containerd|docker|cri-o)://)?(?:(?P<repo>[^ @:]+(?::[^ @/]+)?/[^ @]+)@)?(?P<digest>sha256:[a-f0-9]{64})"
        parsed = re.fullmatch(pattern, image_id) if isinstance(image_id, str) else None
        if not parsed:
            return "inconclusive", ["unrecognized runtime image ID format"], []
        repo, actual = parsed.group("repo", "digest")
        binding = a["platforms"][platform]
        kind = ("platform manifest" if actual == binding["manifest"] else
                "image config" if actual == binding["config"] else
                "OCI index only" if actual == a["index"] else "unexpected")
        evidence.append({"pod_uid": pm["uid"], "platform": platform, "runtime_image_id": image_id,
                         "digest_kind": kind, "platform_manifest": binding["manifest"], "image_config": binding["config"]})
        if repo is not None and repo != a["repository"]:
            issues.append("pod " + pm["uid"] + " runtime repository differs")
        if kind == "OCI index only":
            return "inconclusive", ["runtime exposes index only; platform execution unproved"], evidence
        if kind == "unexpected":
            issues.append("pod " + pm["uid"] + " runtime digest differs")
    if len(active) != n or len(set(active)) != n:
        return "inconclusive", ["unexpected count of unique active owned pods"], evidence
    return ("mismatch" if issues else "match"), sorted(issues), evidence


def assess(doc):
    approval = doc["approval"]
    if type(approval["replicas"]) is not int or not 1 <= approval["replicas"] <= 50:
        raise ValueError("invalid expected replicas")
    if not GIT.fullmatch(approval["revision"]) or not approval["annotations"] or not approval["platforms"]:
        raise ValueError("missing approved provenance")
    refs = [digest(approval["index"])]
    for platform in approval["platforms"].values():
        refs += [digest(platform["manifest"]), digest(platform["config"])]
    desired = digest(approval.get("deployment_digest", approval["index"]))
    if desired != approval["index"] and (len(approval["platforms"]) != 1 or desired not in
                                         {p["manifest"] for p in approval["platforms"].values()}):
        raise ValueError("direct deployment manifest must be the one approved platform")
    if len(refs) != len(set(refs)):
        raise ValueError("ambiguous digest mapping")
    after, deadline = utc(approval["after"]), utc(approval["deadline"])
    if not 0 < (deadline - after).total_seconds() <= 120:
        raise ValueError("invalid verification window")
    results, previous = [], after
    snapshots = doc["samples"]
    if not isinstance(snapshots, list) or len(snapshots) > 20:
        raise ValueError("invalid snapshots")
    for s in snapshots:
        observed = utc(s["observed_at"])
        if not previous < observed <= deadline:
            raise ValueError("out-of-window or unordered sample")
        previous = observed
        verdict, reasons, pods = sample(approval, s, observed)
        results.append({"time": s["observed_at"], "verdict": verdict, "reasons": reasons,
                        "workload_uid": s["deployment"]["metadata"]["uid"],
                        "app_uid": s["application"]["metadata"]["uid"],
                        "revision": s["application"]["status"]["sync"]["revision"], "pods": pods})
    decision, reason = "inconclusive", "need two consistent final observations at least five seconds apart"
    if len(results) >= 2:
        a, b = results[-2:]
        aw = (a["workload_uid"], a["app_uid"])
        bw = (b["workload_uid"], b["app_uid"])
        if (utc(b["time"]) - utc(a["time"])).total_seconds() >= 5 and aw == bw:
            if a["verdict"] == b["verdict"] == "match":
                decision, reason = "pass", "approved release proved in two observations"
            elif a["verdict"] == b["verdict"] == "mismatch" and a["reasons"] == b["reasons"]:
                decision, reason = "fail", "same release discrepancy in two observations"
    if decision == "inconclusive" and utc(doc["capture_ended_at"]) >= deadline:
        reason = "verification window expired without decisive evidence"
    if utc(doc["capture_ended_at"]) < previous:
        raise ValueError("capture end precedes samples")
    return {"decision": decision, "reason": reason, "approved_index": approval["index"], "approved_deployment_digest": desired, "samples": results}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fixture")
    path = cli.parse_args().fixture
    try:
        with open(path, "rb") as f:
            payload = f.read(2_000_001)
        if len(payload) > 2_000_000:
            raise ValueError("oversize input")
        result = assess(json.loads(payload))
    except (KeyError, ValueError, TypeError, AttributeError, OSError, OverflowError) as exc:
        result = {"decision": "inconclusive", "reason": f"invalid or unreadable evidence ({type(exc).__name__})"}
    print(json.dumps(result, sort_keys=True))
    return {"pass": 0, "fail": 1, "inconclusive": 2}[result["decision"]]


if __name__ == "__main__":
    sys.exit(main())
