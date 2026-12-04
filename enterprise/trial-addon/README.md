# Enterprise Trial Helm add-on (qualification candidate)

This chart is separate from the Community Helm release. It does not install,
upgrade, recreate, or remove the Community Job. Installation stores a new
Helm release; an explicit Helm test runs a short-lived, read-only license
preflight. It does not configure or execute a CI promotion gate.

Prerequisites: an existing staging namespace, an invited trial license for the
exact staging app and namespace, and an approved Enterprise image pinned by
digest. Where the image resides in a private OCI registry, provide a separate
read-only registry pull Secret in the same namespace. The live trial currently
provides an image archive; this add-on does not publish it to a registry or
issue registry credentials. Do not put the license or credentials in Git.

For isolated qualification, create a Secret named `ixora-trial-license` from
the downloaded file under the key `ixora-license.json`. With your isolated kube
context and the staging namespace set, use a **new** Helm release name:

```sh
helm --kube-context "$STAGING_CONTEXT" upgrade --install ixora-enterprise-trial \
  ./enterprise/trial-addon --namespace "$STAGING_NAMESPACE" \
  --set-string app="$STAGING_APP" \
  --set-string license.existingSecret=ixora-trial-license \
  --set-string image.ref="$ENTERPRISE_IMAGE_BY_DIGEST" \
  --set-string image.pullSecret="$ENTERPRISE_PULL_SECRET"
helm --kube-context "$STAGING_CONTEXT" test ixora-enterprise-trial \
  --namespace "$STAGING_NAMESPACE" --logs
```

If a pull Secret is unnecessary, omit that override. Qualification must verify
the original Community Job stays unchanged when present and is not recreated
after cleanup, the exact private image pulls, and valid and missing licenses
produce the expected results. Do not use this candidate for production.
