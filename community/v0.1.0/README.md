# Community Edition v0.1.0 source baseline

Source and build inputs for the original Community Edition verifier. The existing v0.1.0 release and its Linux amd64 image remain unchanged. The published OCI image is pinned at `sha256:b041bb17560b1029a8f635bb96d499d450cc283a4b7a545f35a7fadfa8525eca`. A rebuild is not assumed to be byte-identical.

- [Original release](https://github.com/techixora/gitops-release-verification/releases/tag/v0.1.0)
- [Deployment quickstart](../../docs/quickstart.md)
- [Helm chart](../../helm-charts/), [Kubernetes manifests](../../k8s/), and [CI examples](../../ci/)
- [Existing Community license](../../LICENSE) and [third-party notices](../../licenses/)

Run the local tests from this directory with `python3 -B -m unittest -v`; OpenSSL and pdftotext must be available. To prepare a Linux amd64 build, use the compiler wheel URL and checksum in this directory and verify the source against BUILD-INPUTS.sha256 before building the Dockerfile. Keep downloaded wheels and container archives out of Git.
