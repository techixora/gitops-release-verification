# Enterprise license check

The compiled Release Gate candidate verifies an Ed25519 signature before starting the verifier Job. Mount an approved signed license read-only at `/run/secrets/ixora-license.json`. The image includes the public verification key only. It checks product, feature, staging app, namespace, and validity dates. Missing, expired, mismatched, or altered licenses hold promotion. This is an offline check; it does not contact AWS during a customer's pipeline run.

The official licensed image is the enforcement point. The standalone CI scripts are engineering and test utilities, not a licensed customer distribution. Source visibility does not prevent a modified build. The current app and namespace claims do not uniquely identify a customer's cluster; installation identity and revocation are separate production decisions.

## Test expectations

- Verify the exact compiled image accepts the intended staging license and rejects missing, expired, wrong-app, and altered licenses. The license-specific rehearsal does not substitute for a complete Argo CD promotion test.
- `tests/test_issuance_model.py` models 14-day trial and annual purchase eligibility, duplicate events, and retry behavior. Its inputs stand in for already verified events. It is not a webhook, checkout, mail verification service, or production issuer.
- Managed signing happens outside the customer image. Keep certificate private keys, AWS account wiring, payment credentials, customer data, and test license files outside Git.

Do not activate signup or payments from this review branch.
