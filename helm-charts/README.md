# GitOps Release Verification Helm chart

One Helm install sets up the scoped read-only access, immutable verification inputs, and one Kubernetes Job. There is nothing to apply separately. It does not deploy an app, auto-approve a release, or install NGINX.

## Before the install

- Use Helm 3 and kubectl with a dedicated staging workload namespace that already contains your Argo CD-managed app. Confirm the kube context explicitly.
- Use a platform operator allowed to create the chart's RBAC (including the narrowly scoped node reader) and resources in the workload and Argo CD namespaces. The Job's service account gets only the read access needed to verify.
- Make sure your staging nodes can reach ghcr.io. The public verifier image can be pulled without GitHub credentials. The chart pins the published digest by default. You can use a mirror of the same image if your cluster cannot reach GitHub Packages. If the verifier's image pull needs authentication, reference an **existing** pull Secret using `--set image.pullSecret=NAME`.
- Prepare a [target file](../config/samples/target.example.json) and a fresh [approval record](../config/samples/approval.example.json) as described in the [quickstart](../docs/quickstart.md). Use the app's actual names, eligible node names, approved digests, Git revision, build marker, and current approval window. The sample files are not for a real install. Your kubeconfig, registry credentials, and private keys do not belong in either input.

## Install once to verify a release

Run this from the product directory. Select the same staging namespace as `target.json`. Start the run after Argo CD has synced the selected release, within the approval window.

```sh
export STAGING_CONTEXT=team-staging
export APP_NAMESPACE=catalog-staging
export VERIFIER_REPOSITORY=ghcr.io/techixora/gitops-release-verifier-ce
export RUN="verify-$(date -u +%H%M%S)"

helm --kube-context "$STAGING_CONTEXT" install "$RUN" oci://ghcr.io/techixora/charts/gitops-release-verification \
  --version 0.1.0 \
  --namespace "$APP_NAMESPACE" \
  --set-file targetJSON=target.json \
  --set-file approvalJSON=approval.json \
  --set-string image.repository="$VERIFIER_REPOSITORY"
```

To install from a local checkout instead, replace the OCI address with `./helm-charts` and omit `--version`.

The chart starts the Job automatically. Watch the Job, then fetch the logs when it reaches Complete or Failed. Retrieve logs promptly: Kubernetes removes finished Jobs after one hour under the chart's TTL. Access and ConfigMaps remain until you uninstall the Helm release.

```sh
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" get "job/ixora-$RUN" --watch
# Stop the watch with Ctrl+C once Complete or Failed, then run:
kubectl --context "$STAGING_CONTEXT" -n "$APP_NAMESPACE" logs "job/ixora-$RUN" > verification.log
python3 scripts/extract-reports.py reports < verification.log
helm --kube-context "$STAGING_CONTEXT" uninstall "$RUN" --namespace "$APP_NAMESPACE"
```

For the next release, supply a new approval and use a new Helm release name and a fresh run window. Do not upgrade an existing verification Job in place. No Service or Ingress is installed.

### Optional private CA

If your app or registry uses a company CA, leave `app_ca_file` and `registry_ca_file` out of `target.json` for Helm. Add `--set-file trust.caBundle=team-staging-root-ca.pem --set trust.application=true` to the install command. Use `--set trust.registry=true` as needed. Only submit approved public CA certificates. The chart creates the trust ConfigMap and makes it available to the Job.

## License

See the [Tech Ixora Community Edition License](LICENSE) and the [third-party distribution notice](THIRD-PARTY-NOTICE.md).

## Enterprise license preflight (staging candidate)

Community is the default and does not need a license or the Enterprise image.
Enable the optional preflight on the **existing** Helm release only after
creating a Secret named by `enterprise.existingLicenseSecret` in that release's
namespace. The Secret must contain `ixora-license.json`. Do not pass the license
contents as Helm values, commit them to Git, or use the Secret as an image pull
credential. Configure `enterprise.releaseGateImage` with the approved
digest-pinned Enterprise image. Run `helm test` to verify that the signed license
is current and scoped to the configured staging app. The test has no Kubernetes
API token and does not submit a verifier Job or promote anything. CI still needs
to invoke the Enterprise Release Gate explicitly; it validates the license independently.

### Existing Community Helm release: private-registry trial candidate

**Do not apply this in-place upgrade on a customer release.** Disposable Kubernetes testing with Helm 3.19 showed that the same-release upgrade preserves the existing Community Job, but recreates it if it is missing. A finished Community Job expires after one hour by default, so the upgrade can start a new Job with old approval inputs. The values below are for isolated qualification only.

Keep the same release name, namespace, target, approval inputs, and Community
image. Start with a disposable staging cluster. The instructions below assume an
approved private OCI registry already holds the Enterprise image and the trial
operator supplied its verified `repository@sha256:…` reference. The current live
trial delivers an image archive; this example does not create a registry or
convert the browser session into registry credentials.

Create the license Secret from the downloaded `ixora-license.json`. If the registry
requires authentication, provision a separate, read-only image pull Secret in
the same namespace. Keep both Secrets out of Git. Do not use the license or
website verification code as a registry credential.

Write these non-secret overrides to a local values file, replacing the example
image with the approved digest-pinned reference:

```yaml
enterprise:
  enabled: true
  existingLicenseSecret: ixora-enterprise-trial
  releaseGateImage: registry.example.invalid/techixora/enterprise-gate@sha256:<approved-digest>
  pullSecret: ixora-enterprise-registry
```

Omit `pullSecret` if the registry does not require it. Confirm the kube context and
review the rendered Community Job before applying anything. Pass the existing
release values and inputs unchanged, adding only these Enterprise overrides.
Upgrade the existing release with the reviewed chart checkout and run
`helm test` on that release. Helm preflight verifies the license for the staging
app; separately configure the Enterprise CI gate before relying on it for
promotion decisions. Do not use this procedure for a production cluster.

Offline Helm rendering preserved all ten Community resources. In a disposable cluster, the present Job kept its UID, but removing the Job before the next upgrade simulated TTL cleanup and Helm created a new Job with a different UID. Stop before using this path on an existing customer release. A revised candidate must pass both lifecycle cases, then verify the exact private Enterprise image pulls and valid versus missing licenses produce the expected outcomes.

