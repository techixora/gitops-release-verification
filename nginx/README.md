# Optional NGINX documentation server

This target serves two public Markdown documents and a health endpoint. It has no UI, does not accept uploads or run requests, and has no access to cluster credentials or verification reports. The default Docker target is the separate verifier.

From the product directory:

```sh
docker build --target docs-server -t ixora-ce-docs:local .
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1:8080:8080 ixora-ce-docs:local
```

In another shell, check `curl -f http://127.0.0.1:8080/healthz` and open `http://127.0.0.1:8080/quickstart.md`. Keep the service internal unless you deliberately add your own approved HTTPS ingress. Do not mount work directories, credentials, or report volumes.
