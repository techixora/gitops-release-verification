# Verification configuration

- [Input ConfigMaps](configmaps/verification-inputs.example.yaml) provide the target and approval to the Job.
- [RBAC and service account](rbac/access.example.yaml) grant scoped read-only access. RBAC is a separate Kubernetes resource, not something stored inside a ConfigMap.
- [Target and approval samples](samples/) are source inputs for the setup helpers.

Start with the [quickstart](../docs/quickstart.md). The [Job manifest](../k8s/job.yaml) lives in the separate Kubernetes deployment directory.
