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
  --namespace "$STAGING_NAMESPACE"
```

If a pull Secret is unnecessary, omit that override. Run `helm test` without
`--logs`: Helm removes successful hook Pods, and a subsequent log lookup can
report an error even when the preflight itself passed.

The Job has a 45-second deadline that includes scheduling and pulling the
image. If it fails to start, check the Job and Pod events before attributing
the failure to the license. A pull failure or `DeadlineExceeded` is not a
license rejection. Cold pulls on slower customer registries have not been
qualified.

Isolated qualification on December 4, 2026 (Eastern): the add-on preserved the
existing Community Job and did not recreate it after cleanup. A separate run
pulled the exact Enterprise pilot image from an authenticated test registry,
rejected a missing license, and accepted a signed trial license. These checks
did not deploy the add-on to the live platform or qualify a hosted private
registry for customers. Do not use this candidate for production.
