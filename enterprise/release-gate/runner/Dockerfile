FROM docker.io/library/python@sha256:5e965ab0300c6aed2ba5f7446df50334c6895177533418954f4ab5f72cefb9a7 AS compiler
WORKDIR /build
COPY *.whl /tool/
RUN python3 -m pip install --no-index --no-deps /tool/*.whl
COPY gate.py collect_job.py extract_reports.py launch_gate.py ./
RUN set -eu; mkdir /compiled; for m in gate collect_job extract_reports launch_gate; do \
 cython -3 --no-docstrings -o "$m.c" "$m.py"; \
 cc -shared -fPIC -O2 -g0 -ffile-prefix-map=/build=. $(python3-config --includes) \
 "$m.c" -o "/compiled/$m$(python3-config --extension-suffix)"; \
 strip --strip-unneeded "/compiled/$m$(python3-config --extension-suffix)"; done
FROM docker.io/library/python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
LABEL org.opencontainers.image.title="Tech Ixora GitOps Release Verification Enterprise pilot" org.opencontainers.image.version="v0.1.0-pilot.1"
WORKDIR /opt/ixora
COPY --from=compiler --chmod=0444 /compiled/ /opt/ixora/
COPY --chmod=0555 kubectl /usr/local/bin/kubectl
USER 65532:65532
ENTRYPOINT ["python3","-IB","-c","import sys;sys.path.insert(0,'/opt/ixora');from launch_gate import main;raise SystemExit(main())"]
