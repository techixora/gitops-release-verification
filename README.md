<img src="assets/tech-ixora-mark.png" alt="Tech Ixora" width="64" height="64">

# GitOps Release Verification

**Community Edition · Free, self-managed verification solution**

Check whether the release you approved is the one your staging application is actually serving. Community Edition runs as an on-demand, read-only Kubernetes Job for one non-production Argo CD application. It compares the registry, declared deployment, running Pods, and a fresh HTTPS response, then emits a PDF report and separate JSON evidence. The repository extractor also writes a Markdown summary with links to both files.

## Clone this product

```sh
git clone https://github.com/techixora/gitops-release-verification.git
cd gitops-release-verification
```

This is the standalone distribution. The [Community Edition collection](https://github.com/techixora/community-edition) hosts the original v0.1.0 download. Use the [v0.1.1 release](https://github.com/techixora/gitops-release-verification/releases/tag/v0.1.1) for the updated reports.

## Getting started

1. [Read the Kubernetes quickstart](docs/quickstart.md).
2. [Download and verify the compiled Linux x86-64 image](releases/). Use the public GitHub Packages image or mirror it if needed.
3. Configure your application and render a Job from your own release evidence. In CI, run it after your existing Argo CD rollout; the verifier does not deploy or modify your application.

## Install with Helm

Use the [Helm chart](helm-charts/) to create the scoped access, input ConfigMaps, and one verification Job in a single install. Provide your staging target, fresh approval record, and the verifier image path on GitHub Packages or your mirror.

## Enterprise Trial (invite only)

The [14-day Enterprise Trial](https://techixora.com/products/gitops-release-verification/enterprise-trial) is invite-only for one staging application and namespace. Verify your work email on the trial page and download your signed license.

If you already run Community Edition, keep that release as-is. Follow the [Enterprise Helm add-on guide](enterprise/trial-addon/) to install the separate add-on from this repository. Kubernetes pulls the digest-pinned Enterprise image from GitHub Container Registry without a registry login. No image archive or separate chart download is required for this path. The trial page still offers the packaged download as an alternative. Cloning the repository or installing Community does not activate Enterprise.

## Verify each new release through CI

Install the read-only permissions once. You do not need to reinstall the verifier when you release a new build of the same staging application.

1. For each new release, prepare a fresh approval record with the approved image digests, Git revision, build ID, and a current verification window.
2. After Argo CD syncs that release to staging, have your pipeline start a new verifier Job with a unique run ID.
3. Collect `report.md` for the readable summary, `report.pdf` for sharing, and `report.json` for machine-readable evidence. The Job exits when the check finishes; your pipeline can start another Job for the next release.

Start with the [CI template](ci/ci.yaml) and [CI integration guide](ci/). The template runs on demand as shipped. To run it automatically, wire the verification step after the staging deployment and Argo CD sync in your own pipeline. For a manual rerun, follow [the quickstart](docs/quickstart.md#7-run-one-fresh-verification) with a fresh approval window and run ID.

| Path | Contents |
| --- | --- |
| [k8s/](k8s/) | Verification Job manifest (no Kubernetes Service) |
| [config/](config/) | Input ConfigMaps, scoped RBAC, and sample inputs |
| [docs/](docs/) | Quickstart, installation reference, and validation |
| [scripts/](scripts/) | Render access and Job manifests and extract reports |
| [Dockerfile](Dockerfile) | Separate verifier and NGINX documentation targets |
| [nginx/](nginx/) | Optional non-root web server for public documentation |
| [ci/](ci/) | Opt-in CI example for a customer-controlled staging runner |
| [test/](test/) | Offline checks for the public manifests |
| [releases/](releases/) | Versioned download and image digest |
| [licenses/](licenses/) | Distribution notices and third-party inventory |

The verifier's implementation remains private. This edition has no standalone web UI.

[Product overview](https://techixora.com/products/gitops-release-verification)

## Architecture

The verifier runs as a read-only Job inside the staging cluster. It checks one approved release and exits. The cluster pulls the compiled image from GitHub Packages; the Job does not deploy or modify the application.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#ffffff","primaryColor":"#ffffff","primaryTextColor":"#000000","primaryBorderColor":"#000000","lineColor":"#000000","textColor":"#000000","mainBkg":"#ffffff","nodeBorder":"#000000","clusterBkg":"#ffffff","clusterBorder":"#000000","titleColor":"#000000","edgeLabelBackground":"#ffffff","secondaryColor":"#ffffff","tertiaryColor":"#ffffff"}}}%%
flowchart TD
    OP["Engineer or CI after Argo CD sync"] -->|"Helm install with target and approval"| CM
    GHCR["GitHub Packages: compiled verifier image"] -->|"Cluster pulls image by digest"| JOB

    subgraph STAGING["Staging Kubernetes cluster"]
        CM["Immutable input ConfigMaps"] --> JOB["One-time verification Job"]
        JOB -->|"Scoped Kubernetes API reads"| API["Argo CD Application, Deployment, ReplicaSets and Pods"]
        JOB -->|"Fresh HTTPS version request"| APP["Running application"]
    end

    JOB -->|"Read image manifests by digest"| REGISTRY["Application image registry"]
    JOB -->|"Report data in Job logs"| REPORT["PDF, Markdown and JSON reports"]
    classDef default fill:#ffffff,stroke:#000000,color:#000000
    style STAGING fill:#ffffff,stroke:#000000,color:#000000
    linkStyle default stroke:#000000,color:#000000
```

See the [Kubernetes walkthrough](docs/quickstart.md) or the [Helm guide](helm-charts/) for setup and deployment.

## License

This solution is distributed under the [Tech Ixora Community Edition License](LICENSE). The verifier remains proprietary, and third-party components keep [their own terms](licenses/RELEASE-NOTICE.md).
