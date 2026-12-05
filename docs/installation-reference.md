# Tech Ixora GitOps Release Verification Community Edition

Verify that one release approved for one staging Argo CD application is the build actually serving. The on-demand Kubernetes Job checks registry content, the declared workload, the running Pods and fresh HTTPS responses. It does not deploy, remediate or continuously monitor.

Run these commands from the repository root. Sample input files are under [k8s/samples](../config/samples/).

## Prerequisites

- A standard Kubernetes staging cluster with one or more Linux x86-64 nodes available for the Job, and Argo CD managing the selected app. The verifier does not require Kind, a node count, a specific node name, or a cloud provider.
- One dedicated workload namespace, a named Deployment and a named container. The workload's ReplicaSets and Pods must be listable in that namespace; Kubernetes does not restrict those list operations by workload.
- A release record identifying the Git revision and immutable OCI index/platform/config digests, along with the expected build marker. The application must expose an HTTPS endpoint that returns a build-bound release ID. Do not use an environment variable set to the expected value as evidence of what was built.
- The registry must serve manifests by digest over HTTPS without a registry credential from the verifier. Image pull authentication and verifier-side manifest access are different; registry authentication is not supported by this candidate.
- Python 3 and kubectl for the setup helpers. Choose a staging kube context explicitly. A cluster administrator installs scoped read access. An operator with permissions to create Jobs and ConfigMaps and retrieve their logs runs the check. Do not give those write permissions to the verifier ServiceAccount.

## Set up the scope once

Copy the starter target JSON and replace the example names, registry, app URL and node list with your staging values. Use your cluster's verified Kubernetes HTTPS API name; standard in-cluster DNS is usually https://kubernetes.default.svc. List the exact nodes currently eligible to run the app's Pods. If workloads can move onto new nodes, review and refresh the allowlist before verification. Never replace this with a blanket node or Secret permission. Use distinct workload namespaces for distinct Community installations.

```sh
python3 scripts/render-access.py --target target.json > access.json
kubectl --context "$STAGING_CONTEXT" apply -f access.json
```

By default the registry and app use the image's system CA store. For a private CA, create a ConfigMap in the workload namespace from a PEM file containing only trusted CA certificates, never a private key. Set registry_ca_file and/or app_ca_file to /trust/ca.crt in the target JSON and supply --trust-configmap to the run renderer.

```sh
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" create configmap ixora-trust --from-file=ca.crt=your-trusted-ca.pem
```

## Run one fresh verification

Fill an approval JSON from your release record. Use an active UTC verification window no longer than 120 seconds and ensure Argo CD has reconciled the selected release after the window starts. Pin the Job image to the published platform digest from the release notes. Give each Job a new short identifier.

```sh
python3 scripts/render-run.py --target target.json --approval approval.json --image "$PINNED_IMAGE" --run "$RUN" > run.json
kubectl --context "$STAGING_CONTEXT" create -f run.json
# Once the Job is terminal (including a failed check):
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" logs "job/ixora-$RUN" > verification.log
python3 scripts/extract-reports.py reports < verification.log
kubectl --context "$STAGING_CONTEXT" delete -f run.json --ignore-not-found
```

Add --trust-configmap ixora-trust to the first line only when you configured custom trust. A pass confirms agreement across all evidence. A failure reports mismatched evidence. Missing or insufficient evidence is inconclusive, never a pass. Keep logs and reports private to authorized readers; the extractor writes `report.md`, `report.pdf`, and `report.json` into the new report directory. An incomplete verifier log cannot be extracted.

Uninstall by deleting the rendered access.json and any trust ConfigMap you created for this verifier after all Jobs finish. This does not remove your application or Argo CD.

## Compatibility

Designed for standard Kubernetes with the prerequisites above. The portable setup has no fixed topology. See the release notes for the exact environments and image platform verified. Other Kubernetes distributions and architectures have not been independently qualified for this release.
