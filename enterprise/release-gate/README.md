# Enterprise Release Gate

**Verify one Argo CD staging release before your CI pipeline promotes it.** The gate compares a fresh verification result with the release your team approved. It returns **allow** or **hold**; your pipeline owns the promotion. The gate does not deploy or roll back your app, and it does not monitor between runs.

Available as an invite-only staging pilot. Keep your Community installation and use the [Enterprise Trial Helm add-on](../trial-addon/) for license readiness and the pinned runtime image. The add-on's `helm test` does not enable a CI gate. This is not a general Enterprise release or a production deployment guide.

## Release gate architecture

```mermaid
---
config:
  theme: base
  themeVariables:
    background: transparent
    lineColor: "#202020"
    primaryColor: transparent
    primaryTextColor: "#202020"
    primaryBorderColor: "#202020"
    secondaryColor: transparent
    tertiaryColor: transparent
---
flowchart TB
    A["Release approval<br/>Git revision and image digest"] --> C["Staging CI<br/>Confirm Argo CD synced the approved revision"]
    S["Argo CD Application<br/>Observed staging sync revision"] --> C

    C --> L["Enterprise gate launcher<br/>Validate license, target and rendered manifest"]
    I["Rendered verifier Job and ConfigMaps<br/>Staging kubeconfig and signed license · read-only"] --> L

    L -->|"Create per-run resources; capture Job UID"| J["Kubernetes staging namespace<br/>Scoped verifier Job and its owned Pod"]
    J -. "Read" .-> R["Image registry<br/>Exact digest manifest"]
    J -. "Read" .-> K["Kubernetes workload<br/>Declared Deployment and running Pods"]
    J -. "Probe" .-> H["Staging app<br/>Fresh HTTPS release response"]

    J -->|"Job state, container exit code and logs"| X["Evidence collector<br/>Verify Job UID, Pod ownership and result agreement"]
    X -->|"Report, approved release and evidence window"| G{"Enterprise decision<br/>Valid license and fresh evidence match?"}

    G -->|"Yes · exit 0"| Y["Allow<br/>CI can continue its promotion step"]
    G -->|"No · nonzero exit"| N["Hold<br/>CI stops promotion for review"]
    X -. "Extract available reports" .-> O["Private CI output<br/>decision.json and available PDF / JSON evidence"]
    G -. "Write decision and reason" .-> O

    classDef default fill:transparent,stroke:#202020,color:#202020,stroke-width:1px
    linkStyle default stroke:#202020,stroke-width:1px
```

The verifier and gate run as **separate images**. The staging Job checks the release; the Enterprise runtime trusts only evidence tied to that exact Job and checks the signed license again when it makes the decision.

| Result | When it happens | What CI does |
| --- | --- | --- |
| **Allow** · exit `0` | The approved release matches fresh, complete evidence and the license is valid for the app and namespace. | Continue to the team's normal promotion step. |
| **Hold** · nonzero exit | Evidence mismatches, is missing, stale, or inconclusive, or the license isn't authorized. | Stop promotion. Review the reason in `decision.json` and any collected evidence. No rollback is triggered. |

## Set up the staging gate in CI

1. **Prepare staging and approval.** Use one Argo CD-managed staging app. Record the approved Git revision and image digest. Confirm the verifier can read exact-digest registry manifests and that the app's trusted HTTPS endpoint returns a JSON release marker. See the [Community quickstart](../../docs/quickstart.md).
2. **Render a fresh verifier Job.** Use the existing [Helm chart](../../helm-charts/) or [Kubernetes manifests](../../k8s/). Render the per-run Job and input ConfigMaps as a manifest list; use a fresh Job name. See [Kubernetes integration](k8s/).
3. **Configure private inputs.** Give the runner a staging-only kubeconfig and the signed license as protected, read-only files. Pin the gate image by digest using the [add-on guide](../trial-addon/). Give the container user a fresh, private writable output directory. The image defaults to UID `65532`; the CI example explicitly uses its non-root runner UID.
4. **Run after sync.** Use the [staging CI example](ci.yaml) after Argo CD has synced the expected revision. The gate takes these arguments in order:

   ```text
   <staging-context> <namespace> <rendered-manifest-list> <approval-json> <verifier-job-name> <fresh-output-dir>
   ```

5. **Keep the decision and evidence private.** Preserve `decision.json` and any available PDF and JSON reports under your CI artifact policy. Do not commit credentials, signed licenses, reports, or image archives.

## Runtime source and local checks

- [Runtime code](runtime/src/) · [build recipe and dependency pins](runtime/) · [staging pilot issue #14](https://github.com/techixora/gitops-release-verification/issues/14)
- From this directory, run the existing unit and integration checks:

  ```sh
  python3 -B -m unittest discover -s tests/unit -v
  python3 -B -m unittest discover -s tests/integration -v
  ```

- To build the Linux amd64 runtime, review `runtime/BUILD-DEPS.lock` and run `build.sh` from [runtime/](runtime/) with Docker, Bash, curl, and sha256sum. Qualify rebuilt images separately before use.
