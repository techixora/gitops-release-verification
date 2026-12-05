FROM docker.io/library/python@sha256:5e965ab0300c6aed2ba5f7446df50334c6895177533418954f4ab5f72cefb9a7 AS compiler
WORKDIR /build
COPY community/current/*.whl community/v0.1.0/CYTHON-WHEEL.sha256 /tool/
RUN cd /tool && sha256sum -c CYTHON-WHEEL.sha256 && python3 -m pip install --no-index --no-deps /tool/*.whl
COPY community/v0.1.0/verify.py community/v0.1.0/collect.py community/v0.1.0/community.py /build/
COPY community/current/reporting_cli.py community/current/reports_pdf.py scripts/community_report_note.py /build/
RUN set -eu; mkdir /compiled; for m in verify collect community reporting_cli reports_pdf community_report_note; do \
      cython -3 --no-docstrings -o "$m.c" "$m.py"; \
      cc -shared -fPIC -O2 -g0 -ffile-prefix-map=/build=. $(python3-config --includes) \
         "$m.c" -o "/compiled/$m$(python3-config --extension-suffix)"; \
      strip --strip-unneeded "/compiled/$m$(python3-config --extension-suffix)"; \
    done
FROM docker.io/library/python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
LABEL org.opencontainers.image.title="Tech Ixora GitOps Release Verification Community Edition" org.opencontainers.image.vendor="Tech Ixora"
WORKDIR /opt/ixora
COPY --from=compiler --chmod=0444 /compiled/ /opt/ixora/
COPY --chmod=0444 community/current/tech-ixora-mark.jpg /opt/ixora/
USER 65532:65532
ENTRYPOINT ["python3","-IB","-c","import sys;sys.path.insert(0,'/opt/ixora');import reporting_cli;raise SystemExit(reporting_cli.main())"]
