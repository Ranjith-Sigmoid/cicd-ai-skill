# Security guidelines

## Vulnerability scanner options (when the org has none)

| | Trivy | Snyk | Aqua Security |
|---|---|---|---|
| Licence / cost | Open source, free | Commercial SaaS, free tier with limits | Commercial platform |
| Account / secret | None | `SNYK_TOKEN` | Tenant URL, key/secret, scanner token |
| Dependencies (SCA) | Yes | Yes, with fix PRs | Yes |
| Container images | Yes | Yes | Yes, with runtime policy |
| IaC (Dockerfile, Helm, manifests) | Yes (`config`) | Yes (`iac`) | Yes |
| Secrets in code | Yes | No (separate product) | Yes |
| Central dashboard / policy | No (SARIF in GitHub code scanning) | Yes | Yes (assurance policies) |
| Best for | Getting started, no budget, air-gapped | Developer workflow, fix advice | Enterprises already on Aqua |
| Template status | Ready | Ready | **Placeholder**: confirm values with the Aqua admin |

Recommend Trivy as the default when there is no preference. Never add a scanner without
the user's choice.

## Severity policy

```yaml
thresholds: {critical: block, high: block, medium: warn, low: report}
```

- CRITICAL always blocks. HIGH is the team's decision.
- In CI, blocking levels map to Trivy `severity` + `exit-code: 1`, Snyk
  `--severity-threshold` (the lowest blocking level), or Aqua assurance policies.
- Exceptions go in `ignore:` with `until` and `reason`. Expired exceptions stop applying.
- `scripts/check-severity.sh --policy <file> <report>` applies the same policy to Trivy
  JSON, Snyk JSON or SARIF locally (used in pre-deploy validation).
- The CI pipeline enforces the **block** levels only. `warn`/`report` findings show up
  in the SARIF upload, and the `ignore:` list is applied by `check-severity.sh`, not by
  the scanner in CI. For Trivy, copy active exceptions into a `.trivyignore` at the repo
  root so CI honours them too.
- `ignore-unfixed: true` is used for gating because a team can't fix what has no patch.
  Those findings still appear in the SARIF report.

## Code quality options

| Tool | Hosting | Notes |
|---|---|---|
| SonarQube | Self-hosted | Quality gate with `sonar.qualitygate.wait=true`; needs `SONAR_HOST_URL` and `SONAR_TOKEN` |
| SonarCloud | SaaS | Same action; needs `SONAR_ORGANIZATION` |
| GitHub CodeQL | GitHub | Separate `codeql.yml`; free for public repos, needs Advanced Security for private ones |

## Secrets and configuration

- Never put secrets in Dockerfiles, workflow YAML, manifests, values files or source code.
  `scripts/scan-secrets.sh` checks all of them. Add `aks-cicd:allow-secret` on a line only
  for documented false positives.
- **Application secrets** go in Azure Key Vault, read through the Secrets Store CSI driver
  (AKS add-on `azure-keyvault-secrets-provider`) with **workload identity**:
  1. The platform team creates a user-assigned identity and grants it `Key Vault Secrets User`
     on the vault.
  2. Federated credential subject: `system:serviceaccount:<namespace>:<service>`, issuer
     = the cluster's OIDC issuer URL.
  3. In values: `serviceAccount.workloadIdentity.enabled/clientId` and `keyVault.name/tenantId/objects`.
  The chart syncs the objects into a Kubernetes Secret `<service>-kv` and maps them to env vars.
- **Non-secret config** goes in `env:` (ConfigMap). Changes roll the pods through a
  checksum annotation.
- **Pipeline secrets** (scanner tokens) go in GitHub Secrets, environment-scoped where they differ.
- Workload identity also covers app-to-Azure calls (Storage, Service Bus, SQL with Entra
  auth). Prefer it to connection strings with keys.

## Workflow hardening

- Least-privilege `permissions:` (top-level `contents: read`, with `id-token: write` only
  on jobs that log in to Azure).
- Pin third-party actions to commit SHAs before production. Templates use version tags
  for readability, and `validate-workflows.sh` reports them as INFO.
- Don't use `pull_request_target` with a checkout of PR code. Don't interpolate
  `github.event.*` text into `run:`.
- Fork PRs get no OIDC token or secrets, so the push and scan steps that need tokens are
  skipped or fail. That's expected.
