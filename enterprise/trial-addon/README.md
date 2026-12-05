# Enterprise Trial Helm add-on

Keep the existing Community installation and install the add-on as a separate
Helm release. The add-on does not own, rerun, or remove Community resources.
The compiled Linux/amd64 Enterprise image is public to pull; Enterprise use
requires a signed, unexpired license scoped to the staging app and namespace.
No registry login, image archive, or separate chart download is required.

## Install and verify

From a checkout of the public repository, obtain your signed license from the
[invite-only trial](https://techixora.com/products/gitops-release-verification/enterprise-trial).
Set `STAGING_CONTEXT`, `STAGING_NAMESPACE`, and `STAGING_APP` to the intended
staging context and the values bound to that license. Set `LICENSE_FILE` to its
local path. Do not commit the license.

```sh
kubectl --context "$STAGING_CONTEXT" -n "$STAGING_NAMESPACE" \
  create secret generic ixora-trial-license --from-file=ixora-license.json="$LICENSE_FILE"
helm --kube-context "$STAGING_CONTEXT" upgrade --install ixora-enterprise-trial \
  ./enterprise/trial-addon --namespace "$STAGING_NAMESPACE" \
  --set-string app="$STAGING_APP" --set-string license.existingSecret=ixora-trial-license
helm --kube-context "$STAGING_CONTEXT" test ixora-enterprise-trial \
  --namespace "$STAGING_NAMESPACE"
```

Run the Helm test without `--logs`: a successful hook removes its Pod. If the
test cannot start, check the Pod events. A failed pull or scheduling deadline is
not a license rejection. The chart pins the Enterprise image by digest. Set
`image.ref` and optionally `image.pullSecret` only if using an approved mirror.

## Use the release gate

The Helm test checks readiness; it does not turn on CI promotion. When ready to
run the actual gate, use the [staging CI example](../release-gate/ci.yaml) with
the chart's pinned image reference as `IXORA_ENTERPRISE_RELEASE_GATE_IMAGE` and
the same signed license supplied as a private, read-only runner file. Follow the
[staging setup](../release-gate/README.md) for kubeconfig, the approved revision,
and the rendered verifier Job. The runtime revalidates the license at the
promotion decision, not just in the Helm hook. It returns hold without a valid
license for the app and namespace. The public image contains no customer
license or signing private key. See [distribution notices](IMAGE-NOTICE.md).

To remove the add-on, uninstall only `ixora-enterprise-trial`. Helm does not
remove the existing Community release or the separately created license
Secret. Remove that Secret only if no other workload uses it.
