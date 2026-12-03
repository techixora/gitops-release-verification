# Enterprise Release Gate

Staging-test candidate tracked by [issue #14](https://github.com/techixora/gitops-release-verification/issues/14). The gate was rehearsed in an isolated lab. No customer staging test, general trial, or Enterprise v1.0 release is represented by this branch. Enterprise source use and redistribution terms, and key enforcement for the official build, are separate release decisions. The local image candidate includes offline license verification. See [license checks and test scope](LICENSING-REHEARSAL.md). It has not been released.

- [runtime/](runtime/) holds the Linux amd64 build recipe and compiled runtime inputs.
- [ci/ci.yaml](ci/ci.yaml) is the single example CI workflow. Runtime code is under [runtime/src/](runtime/src/). Invoke the gate only after the expected Argo CD staging sync.
- Use the repository’s existing [Kubernetes manifests](../../k8s/), [Helm chart](../../helm-charts/), and [Community quickstart](../../docs/quickstart.md) for the verifier Job. The runner and verifier are separate images; this does not add a separate Enterprise chart.

The runner takes the staging context, namespace, rendered verifier Job list, approval JSON, Job name, and a fresh output directory, in that order. Supply a staging-only kubeconfig from CI at runtime, not from Git or the image. Use read-only inputs and a private writable output mount owned by UID 65532. Only exit 0 allows continuation. Preserve decision.json and any PDF and JSON evidence in private CI artifacts. Do not enable automatic rollback. Confirm the app's trusted HTTPS JSON release marker and direct digest manifest access from the verifier before the staging test.

From this directory, run `python3 -B -m unittest discover -s tests/unit -v` and `python3 -B -m unittest discover -s tests/integration -v`. See [Kubernetes integration](k8s/) for where the Job manifests live. The runtime/ build recipe pins the compiler, base images and kubectl; review BUILD-DEPS.lock, then run build.sh from that directory with Docker, Bash, curl and sha256sum. Qualify any rebuilt image separately. Do not commit credentials, reports or image archives.
