# Unified Helm qualification

These checks verify receipts from a disposable staging run. They do not create a cluster, issue a license, enable a CI workflow, or promote a release.

| Test | Collect from staging | Receipt check |
| --- | --- | --- |
| T40 | Render the original and candidate charts with identical values and Enterprise off. | Capture both manifests and run `render-parity BEFORE AFTER`. |
| T41 | Install the baseline, enable Enterprise on the same Helm release, and observe Helm revision 2. Record the original and upgraded Community Job UIDs and the deployed manifests. | Run `upgrade BEFORE AFTER --before-uid UID --after-uid UID`. |
| T42 | Run the Enterprise Helm test with the exact candidate image and no license in the referenced Secret. Save the container log by Job name before cleanup. | Run `no-license-preflight LOG --exit-code STATUS`. |
| T43 | Run the Enterprise Helm test with a disposable signing key and an app-scoped license. Record the test-only image identity and save its log. | Run `valid-license-preflight LOG --exit-code STATUS`. |
| T44 | After upgrade, run the compiled CI gate with no license and matching staging inputs. Confirm the verifier Job was not created. | Run `no-license-promotion DECISION --exit-code STATUS --verifier-job absent`. |
| T45 | After upgrade, sync the synthetic app with Argo CD, mount a valid app-scoped license, and run the gate with matching release evidence. Keep the observed verifier Job UID and both reports. | Run `valid-license-promotion DECISION --exit-code STATUS --job-uid UID --report-json REPORT --report-pdf REPORT`. |

Run each subcommand with `python3 enterprise/release-gate/tests/integration/check_unified_helm.py`. Record the arguments with the staging result. A test-key result does not qualify production signing or license delivery.

Mount the signed license read-only at `/run/secrets/ixora-license.json`. If the gate runs in a Pod with an in-cluster service account, project the short-lived token and CA at a separate path such as `/var/run/ixora-k8s` rather than nesting the service-account mount below the license mount. Use scoped permissions and keep the root filesystem read-only. Capture any pod startup error before deleting the disposable cluster. Never commit license files, signing keys, service-account tokens, or live kubeconfigs.
