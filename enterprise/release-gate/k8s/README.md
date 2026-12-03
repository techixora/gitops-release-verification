# Release Gate Kubernetes integration

The product-level [Kubernetes Job manifests](../../../k8s/) and [Helm chart](../../../helm-charts/) define the verifier that runs in staging. Enterprise reuses that verifier; this directory does not duplicate its manifests.

The Release Gate runs in CI. Its launcher submits the staging Job. The Python collector reads the Job and its evidence through the Kubernetes API, then the gate evaluates promotion. Those files are application code, not cluster manifests. See the [Release Gate guide](../README.md) and the [installation reference](../../../docs/installation-reference.md).

## Preview the shared Job for Enterprise

From the repository root:

```sh
kubectl kustomize enterprise/release-gate/k8s
```

The overlay references the root verifier Job, pins the same public Community verifier image, and marks the Job and Pod template for Enterprise. It does not deploy the issuer, create credentials, or create the per-run ConfigMaps. The rendered Job still has sample input names. Use the Release Gate guide and the product's render helpers to generate inputs for a real staging run; do not apply this preview unchanged.
