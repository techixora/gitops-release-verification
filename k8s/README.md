# Kubernetes deployment

[job.yaml](job.yaml) shows the one-time verification Job. It references input ConfigMaps and uses the ServiceAccount defined under [config/](../config/).

- The verifier has no Kubernetes Service or Ingress. It opens no listening port, runs once, and exits.
- [NGINX](../nginx/) is an optional, separate documentation container. It is not part of the verifier manifest.
- The checked-in manifest contains placeholders. Follow the [quickstart](../docs/quickstart.md) to generate and run it for your staging application.
