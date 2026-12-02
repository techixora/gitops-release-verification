# Community Edition releases

The compiled downloads are published in the Community Edition umbrella repository. The current release is [v0.1.0](https://github.com/techixora/community-edition/releases/tag/v0.1.0).

- [Linux x86-64 OCI verifier image](https://github.com/techixora/community-edition/releases/download/v0.1.0/techixora-gitops-release-verifier-ce-linux-amd64.oci.tar)
- [SHA-256 checksums](https://github.com/techixora/community-edition/releases/download/v0.1.0/SHA256SUMS)
- [Third-party Debian source](https://github.com/techixora/community-edition/releases/download/v0.1.0/debian-bookworm-corresponding-source.tar)
- [Image manifest digest and registry import guidance](IMAGE.txt)
- [Distribution notices](../licenses/RELEASE-NOTICE.md)

You can browse the [Kubernetes configuration](../k8s/) and follow the [quickstart](../docs/quickstart.md) without extracting a setup archive. The verifier image itself is an OCI archive for import into a registry.

## Direct registry access

- Helm: `oci://ghcr.io/techixora/charts/gitops-release-verification`, version `0.1.0`.
- Verifier: `ghcr.io/techixora/gitops-release-verifier-ce:v0.1.0`. Use the exact digest in [IMAGE.txt](IMAGE.txt) for deployments.

The archive remains available for offline use or mirroring. Follow the [Helm guide](../helm-charts/) to deploy.
