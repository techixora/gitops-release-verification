# Release Gate Kubernetes integration

The product-level [Kubernetes Job manifests](../../../k8s/) and [Helm chart](../../../helm-charts/) define the verifier that runs in staging. Enterprise reuses that verifier; this directory does not duplicate its manifests.

The Release Gate runs in CI. Its launcher submits the staging Job. The Python collector reads the Job and its evidence through the Kubernetes API, then the gate evaluates promotion. Those files are application code, not cluster manifests. See the [Release Gate guide](../README.md) and the [installation reference](../../../docs/installation-reference.md).
