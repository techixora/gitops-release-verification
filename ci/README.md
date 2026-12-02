# CI integration

The verifier is a separate Kubernetes Job. Keep your application image, rollout pipeline, and credentials separate. After Argo CD syncs the staging release, pass its real approval record and run the Job against the running service.

- [ci.yaml](ci.yaml) is a workflow template for your repository. Copy it under your own .github/workflows directory and adjust paths.
- Create a dedicated, controlled Linux x86-64 runner labelled ixora-staging, configured for your staging Kubernetes context with permissions to create/delete verifier Jobs and their input ConfigMaps and read their logs. Do not use production credentials or run this template from untrusted pull requests.
- Configure repository variables IXORA_STAGING_CONTEXT and IXORA_VERIFIER_IMAGE. The latter must be the image imported into your registry, pinned to the manifest digest published in [IMAGE.txt](../releases/IMAGE.txt).
- Install scoped access once as described in the [quickstart](../docs/quickstart.md). Use a target JSON and a fresh approval from your own pipeline. The example runs on demand; wire it after your existing staging deploy and Argo CD sync, not before.
- Report files remain on the controlled runner for the duration of the job. The example does not upload evidence to GitHub. Set retention and access controls for your own evidence separately.

## Optional Docker wrapper

Run the following from the product directory. This builds a wrapper from the existing compiled image. It does not build the verifier from source or include your app configuration. The normal Kubernetes Job can use the original verified image directly.

```sh
docker build --platform linux/amd64 \
  --build-arg VERIFIER_IMAGE="$PINNED_IMAGE" \
  -t ixora-verifier-wrapper:local .
```
