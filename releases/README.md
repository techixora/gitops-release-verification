# Community Edition releases

[Community Edition v0.1.1](https://github.com/techixora/gitops-release-verification/releases/tag/v0.1.1) includes the Linux amd64 verifier, the Helm chart and their checksums.

- [Linux x86-64 OCI verifier image](https://github.com/techixora/gitops-release-verification/releases/download/v0.1.1/techixora-gitops-release-verifier-ce-linux-amd64.oci.tar)
- [SHA-256 checksums](https://github.com/techixora/gitops-release-verification/releases/download/v0.1.1/SHA256SUMS)
- [Third-party Debian source](https://github.com/techixora/gitops-release-verification/releases/download/v0.1.1/debian-bookworm-corresponding-source.tar)
- [Image manifest digest and registry import guidance](IMAGE.txt)
- [Distribution notices](../licenses/RELEASE-NOTICE.md)

You can browse the [Kubernetes configuration](../k8s/) and follow the [quickstart](../docs/quickstart.md) without extracting a setup archive. The verifier image itself is an OCI archive for import into a registry.

## Direct registry access

- Helm: `oci://ghcr.io/techixora/charts/gitops-release-verification`, version `0.1.1`.
- Verifier: `ghcr.io/techixora/gitops-release-verifier-ce:v0.1.1`. Use the exact digest in [IMAGE.txt](IMAGE.txt) for deployments.

The archive remains available for offline use or mirroring. Follow the [Helm guide](../helm-charts/) to deploy.
