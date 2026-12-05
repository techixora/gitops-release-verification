# Community report build

This source builds the successor to the v0.1.0 Community verifier. It uses the same evidence collection, verdict implementation, exit codes and JSON/PDF log format. The image generates the branded PDF. The repository extractor renders Markdown from the emitted JSON and writes the original PDF and JSON alongside it.

## Build on Linux amd64

Run these commands from the repository root. Download the compiler wheel pinned in the v0.1.0 baseline. The Docker build verifies its checksum before installing it.

```sh
wheel_url=$(cat community/v0.1.0/CYTHON-WHEEL-URL.txt)
curl --fail --location "$wheel_url" --output "community/current/${wheel_url##*/}"
sha256sum -c community/current/BUILD-INPUTS.sha256
docker build --platform linux/amd64 -f community/current/Dockerfile -t ixora-community:report-bundle .
```

## Check the reports offline

```sh
python3 -B -m unittest discover -s community/current -p 'test_*.py'
```

The tests exercise report extraction without Kubernetes. The maintained [setup guide](../../docs/quickstart.md) uses the published image until its successor has a release digest. Image and chart publication belong to the Community release process.
