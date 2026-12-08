# Run your first Community Edition verification

This guide checks one release for one staging application already managed by Argo CD. It does not roll out the application for you. The verifier runs once as a Kubernetes Job and writes a PDF report and a JSON evidence file. The examples use a staging app called `catalog-staging`; replace the example values with yours.

## 1. Before you start

| You need | How to check |
| --- | --- |
| A staging Kubernetes cluster and an existing Argo CD Application | Run `kubectl config get-contexts`, then select your staging context below. You do not need Kind specifically. |
| A Linux x86-64 (AMD64) Kubernetes node for the verifier Job | List matching nodes in step 2. This release has only been built for Linux AMD64. |
| A workstation with Git, kubectl, Python 3, curl, and SHA-256 tooling | Use `git --version`, `kubectl version --client`, `python3 --version`, `curl --version`, and `command -v sha256sum`. On macOS, `shasum -a 256` is an alternative to `sha256sum`. The walkthrough uses a Bash-compatible shell. |
| Optional: Skopeo or a digest-preserving tool for mirroring | The public GitHub registry is the default. Use Skopeo only if your cluster needs an internal mirror. |
| Your staging app's registry and HTTPS version endpoint | The verifier must read the app's image manifests by digest over HTTPS without supplying registry credentials. The app endpoint must return a build ID embedded in the application, not a value supplied by the verifier. |
| A cluster administrator and a staging operator | The administrator installs the scoped access once. The operator must be able to create and read verifier Jobs and ConfigMaps, read Job logs, and clean up its own resources. The verifier account itself has read-only access. |
| Optional tools | OpenSSL for checking a private CA file; Docker for the optional wrapper or NGINX target; Python 3 with PyYAML if you run the repository's offline tests. None are required for a normal Job using public certificates. |

The image was tested on Kubernetes 1.36.1 with Argo CD 3.3.19. Other setups must meet the above requirements. See [validation](validation.md).

## 2. Identify your staging app and its eligible nodes

```sh
git clone https://github.com/techixora/gitops-release-verification.git
cd gitops-release-verification

export STAGING_CONTEXT=team-staging
export ARGO_NAMESPACE=argocd
export ARGO_APP=catalog-staging
export APP_NAMESPACE=catalog-staging
export DEPLOYMENT=catalog-api

kubectl config get-contexts "$STAGING_CONTEXT"
kubectl --context "$STAGING_CONTEXT" -n "$ARGO_NAMESPACE" get application "$ARGO_APP"
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" get deployment "$DEPLOYMENT"
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" get pods -o wide
kubectl --context "$STAGING_CONTEXT" get nodes -L kubernetes.io/os,kubernetes.io/arch
kubectl --context "$STAGING_CONTEXT" get nodes -l kubernetes.io/os=linux,kubernetes.io/arch=amd64
kubectl --context "$STAGING_CONTEXT" -n default get service kubernetes
```

Use a dedicated workload namespace, separate from the Argo CD namespace. Use the node names shown in the Pods' NODE column and confirm with your cluster administrator which other nodes the app can move to. For example, your app might be allowed on `staging-worker-01` and `staging-worker-02`. Put both exact names in the target's `nodes` list. This lets the verifier read only those named nodes. Do not grant blanket node access to work around a missing name. The verifier Job itself also needs at least one ready Linux AMD64 node.

For the Kubernetes API URL inside the Job, start with `https://kubernetes.default.svc`. That is the usual in-cluster DNS name for the Kubernetes API Service. Use your cluster administrator's verified API hostname if your cluster uses a different name. Keep HTTPS and certificate validation enabled.

List the deployed containers and current images:

```sh
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" get deployment "$DEPLOYMENT" \
  -o 'jsonpath={range .spec.template.spec.containers[*]}{.name}{" "}{.image}{"\n"}{end}'
```

## 3. Use the published verifier image

Staging nodes that can reach GitHub Packages can pull the compiled verifier without a GitHub token or an import step. Use the verified Linux x86-64 image by digest:

```sh
export PINNED_IMAGE=ghcr.io/techixora/gitops-release-verifier-ce@sha256:1e5201b5878c4339f3a315071d6a5077d117ca0c53d04cf08fb38c289786ba92
```

### Optional: import the image into your own registry

Download the image and checksum file, then verify the specific image archive. Replace the destination registry below. Follow your registry's normal login process for the import; do not put credentials in the examples or source control.

```sh
RELEASE=https://github.com/techixora/gitops-release-verification/releases/download/v0.1.1
OCI=techixora-gitops-release-verifier-ce-linux-amd64.oci.tar
curl -fLO "$RELEASE/$OCI"
curl -fLO "$RELEASE/SHA256SUMS"
awk -v asset="$OCI" '$2 == asset' SHA256SUMS | sha256sum -c -

REGISTRY_IMAGE=registry.team.example/infra/ixora-release-verifier
DIGEST=sha256:1e5201b5878c4339f3a315071d6a5077d117ca0c53d04cf08fb38c289786ba92
skopeo copy --preserve-digests "oci-archive:$OCI" "docker://$REGISTRY_IMAGE:v0.1.1"
export PINNED_IMAGE="$REGISTRY_IMAGE@$DIGEST"
test "$(skopeo inspect --format '{{.Digest}}' "docker://$PINNED_IMAGE")" = "$DIGEST"
```

If the digest does not match, stop before deploying. This is the verifier image. It is separate from the application image being verified. See [the release artifacts](../releases/).

## 4. Set the target

Copy the [target example](../config/samples/target.example.json):

```sh
cp config/samples/target.example.json target.json
```

Edit `target.json`. A filled example looks like this (all hostnames here are illustrative):

```json
{
  "server": "https://kubernetes.default.svc",
  "app_namespace": "argocd",
  "app": "catalog-staging",
  "namespace": "catalog-staging",
  "deployment": "catalog-api",
  "container": "api",
  "repository": "registry.team.example/apps/catalog-api",
  "nodes": ["staging-worker-01", "staging-worker-02"],
  "release_marker_url": "https://catalog.staging.team.example/version"
}
```

`repository` is the app image path, with no tag or digest at the end. The HTTPS version endpoint must be reachable from the Job and return a JSON object with a top-level `release_id` string. For example, `https://catalog.staging.team.example/version` could return `{"release_id":"catalog-2026-12-02.3"}`. That value must come from the running build and match `release_marker` in the approval record. A plain-text response is not accepted. Never configure the app to echo a value from the verifier. A workstation check is useful, but verify separately that staging Pods can reach the same endpoint and registry.

```sh
curl --fail --show-error --silent https://catalog.staging.team.example/version
```

## 5. Decide whether to add a certificate authority (CA)

A CA is the signer your verifier trusts when it opens an HTTPS connection. For endpoints signed by a public CA, the verifier image already has a system trust store. Leave the custom settings out.

If your internal app or registry uses a company CA, obtain the **public CA certificate** from your platform or security team. Never mount a private key. This example trusts a company CA for the app:

```sh
openssl x509 -in ./team-staging-root-ca.pem -noout -subject -issuer -dates
curl --cacert ./team-staging-root-ca.pem --fail --show-error --silent \
  https://catalog.staging.team.example/version

kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" create configmap ixora-trust \
  --from-file=ca.crt=./team-staging-root-ca.pem
```

Add `"app_ca_file": "/trust/ca.crt"` to `target.json`. If the app image registry also uses that CA, add `"registry_ca_file": "/trust/ca.crt"` as well. The file name in the ConfigMap and these paths must match. Use the `--trust-configmap ixora-trust` option when rendering the Job in step 7. If the two endpoints use different approved CAs, ask your platform team for a PEM bundle containing the appropriate public CA certificates. Do not use `curl -k` or disable TLS verification. This setting is for the registry and application HTTPS connections, not the Kubernetes API trust settings.

## 6. Have your administrator install the read-only permissions

Render the manifest for your inputs. Review the rendered namespaces, Argo CD Application, Deployment, service account and node allowlist before applying it. See [the sample YAML](../config/rbac/access.example.yaml) for its shape.

```sh
python3 scripts/render-access.py --target target.json > access.json
kubectl --context "$STAGING_CONTEXT" apply -f access.json

SA="system:serviceaccount:$APP_NAMESPACE:release-verifier"
kubectl --context "$STAGING_CONTEXT" auth can-i get "deployment/$DEPLOYMENT" \
  -n "$APP_NAMESPACE" --as="$SA"
kubectl --context "$STAGING_CONTEXT" auth can-i get secrets -n "$APP_NAMESPACE" --as="$SA"
kubectl --context "$STAGING_CONTEXT" auth can-i patch deployments -n "$APP_NAMESPACE" --as="$SA"
```

Expected answers: **yes**, **no**, **no**. Run these impersonation checks as an administrator who can use `--as`. If the service account can read Secrets or patch Deployments, stop and review other role bindings before using it. The access manifest also permits a named Argo CD Application read, Pod and ReplicaSet lists in the target namespace, and reads of only the listed nodes. Do not use the sample YAML without editing it.

## 7. Run one fresh verification

Copy the [approval example](../config/samples/approval.example.json) to `approval.json`. Fill it from the **approved release record**, not from the possibly stale running Pod. Use the real app Git commit, approved registry index and platform manifest digest, image config digest for each supported app platform, expected deployment image digest, expected replicas, applicable annotations, and expected build marker. The sample digest values are placeholders.

Set `after` and `deadline` in UTC. Use a fresh window no longer than 120 seconds, coordinate it with the staged release, and ensure Argo CD records reconciliation for the selected release after `after`. A valid example window is `2026-12-02T15:40:00Z` through `2026-12-02T15:41:30Z`; use current timestamps for your run. Prepare the rest of the record and confirm image access before that window starts.

```sh
cp config/samples/approval.example.json approval.json
# Edit approval.json as described above before running the next commands.
export RUN="verify-$(date -u +%H%M%S)"
python3 scripts/render-run.py --target target.json --approval approval.json \
  --image "$PINNED_IMAGE" --run "$RUN" > run.json
kubectl --context "$STAGING_CONTEXT" create -f run.json
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" get "job/ixora-$RUN" --watch
```

If you created the custom trust ConfigMap, add `--trust-configmap ixora-trust` to the renderer command before redirecting to `run.json`. The [Job YAML](../k8s/job.yaml) and [input ConfigMaps](../config/configmaps/configmap.yaml) show the resources separately. The renderer uses your real values rather than that sample.

## 8. Retrieve both reports and clean up

Once the Job is terminal (Complete or Failed), stop the watch with Ctrl+C. Retrieve the reports for **both** outcomes; a failed check may correctly identify a stale release.

```sh
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" logs "job/ixora-$RUN" > verification.log
python3 scripts/extract-reports.py reports < verification.log
ls -l reports/report.md reports/report.pdf reports/report.json
python3 -m json.tool reports/report.json
kubectl --context "$STAGING_CONTEXT" delete -f run.json --ignore-not-found
```

Open `reports/report.md` to read the outcome, checks and reasons, and follow its relative links to the PDF and JSON. Keep the three files together and restrict the reports and Job logs to authorized readers. The extractor preserves the PDF supplied by the image and the exact JSON evidence from its log. The v0.1.1 verifier generates the branded PDF. Extracting an older log preserves its original PDF. A pass means the evidence agrees. A failure means the evidence shows a mismatch. An inconclusive result means there was not enough evidence to decide. If the Pod never starts or the Job emits no reports, the check is incomplete.

| If you see | Check first |
| --- | --- |
| `ImagePullBackOff` | Check the verifier registry path and exact digest and whether the selected staging nodes can pull it. |
| `Pending` | Inspect Job Pod events and confirm a ready Linux AMD64 node is available and eligible. |
| `Forbidden` | Confirm the Job uses `release-verifier` and its access was rendered for the right namespaces and names. |
| HTTPS certificate or DNS error | Confirm the staging Pod can resolve the host, the certificate covers that hostname, and the relevant CA was mounted. |
| Inconclusive because the time window expired | Prepare the image and access before starting; retry with a new approved window and a new run ID. |

To remove the verifier installation after all Jobs finish, have the administrator delete the same rendered `access.json` and delete `ixora-trust` only if you created it for this verifier. This leaves the app and Argo CD untouched. For pipeline integration, see [CI](../ci/). The [optional NGINX container](../nginx/) serves public documentation only; it is not required to verify a release.
