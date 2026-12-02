# Keep the one-shot verifier and the optional public documentation server separate.
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03
ARG VERIFIER_IMAGE=registry.example.invalid/techixora/gitops-release-verifier:import-first

FROM ${NGINX_IMAGE} AS docs-server
LABEL org.opencontainers.image.title="GitOps Release Verification documentation" \
      org.opencontainers.image.vendor="Tech Ixora" \
      org.opencontainers.image.description="Static public documentation; no application evidence or credentials"
COPY --chown=101:101 nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --chown=101:101 docs/quickstart.md docs/validation.md /usr/share/nginx/html/
USER 101:101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
ENTRYPOINT ["/usr/sbin/nginx"]
CMD ["-g", "daemon off;"]

FROM ${VERIFIER_IMAGE} AS verifier
LABEL org.opencontainers.image.title="GitOps Release Verification Community Edition" \
      org.opencontainers.image.vendor="Tech Ixora" \
      org.opencontainers.image.description="One-shot, read-only Kubernetes release verifier"
USER 65532:65532
