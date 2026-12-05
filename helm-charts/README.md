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
  --version 0.1.1 \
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

The repository extractor writes `reports/report.md`, `reports/report.pdf`, and `reports/report.json`. Keep the three files together so the Markdown links open the matching evidence.

For the next release, supply a new approval and use a new Helm release name and a fresh run window. Do not upgrade an existing verification Job in place. No Service or Ingress is installed.

### Optional private CA

If your app or registry uses a company CA, leave `app_ca_file` and `registry_ca_file` out of `target.json` for Helm. Add `--set-file trust.caBundle=team-staging-root-ca.pem --set trust.application=true` to the install command. Use `--set trust.registry=true` as needed. Only submit approved public CA certificates. The chart creates the trust ConfigMap and makes it available to the Job.

## License

See the [Tech Ixora Community Edition License](LICENSE) and the [third-party distribution notice](THIRD-PARTY-NOTICE.md).

## Enterprise Trial for existing Community installs

Keep this Community Helm release unchanged. Verify your work email through the
[invite-only Enterprise Trial](https://techixora.com/products/gitops-release-verification/enterprise-trial),
download the signed license, then follow the
[Enterprise Helm add-on guide](../enterprise/trial-addon/) to install it as a
separate release in the licensed staging namespace. Kubernetes pulls the
digest-pinned Enterprise image from GitHub Container Registry. No registry
login, image archive, or separate chart download is needed for this path.

Do not upgrade the Community release in place to activate Enterprise. Helm can
recreate the Community verification Job after its normal cleanup, which can
rerun verification with stale approval inputs. The separate add-on avoids
that. Its Helm test checks the license but does not enable the
[Enterprise CI release gate](../enterprise/release-gate/README.md).
