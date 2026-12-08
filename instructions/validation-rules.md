# Validation rules

Run after every generation step:

```
"${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" validate_artifacts.py <repo> --json .devops/validation-report.json
```

Add `--allow-network` only after the user grants C for provider downloads (needed for `terraform validate`; it downloads from the public registry and does not touch the cloud account, so E is not needed). Record it: `consent.py grant <plan> C --scope "terraform provider download for validate"`.

| Artifact | Checks |
|---|---|
| Terraform | terraform fmt -check; terraform validate (needs init: network); tflint if installed; built-in rules (pinned providers, literal secrets, 0.0.0.0/0) |
| Dockerfile | hadolint if installed; built-in rules (tag pinned, non-root USER, no secrets in ENV/ARG, COPY over ADD, apt/pip hygiene, multi-stage hint) |
| Compose | docker compose config -q |
| Kubernetes | kubeconform if installed; built-in security rules (pinned images, non-root, no privileged, limits, probes, no literal secrets) |
| Helm | helm lint; helm template per values file; rendered output through the Kubernetes rules |
| GitHub Actions | actionlint; gate rules (deploy needs a test job, no secret echo, permissions block, OIDC hint) |
| Azure Pipelines | structure rules (deployment jobs use environments, deploy not first); server validation not executed without an org |
| GitLab CI | YAML parse; server lint not executed without a token |
| CloudFormation / Bicep | cfn-lint / bicep build if installed |
| All files | secret exposure scan |
| Plan | `validate_plan.py` (schema, catalog, client rules, consent rules) |

Status words, used exactly:

- **passed** — the check ran with no errors.
- **failed** — the check ran and found errors. Fix and re-run before delivery.
- **not executed** — skipped because it needs access the user has not granted.
- **blocked** — the tool is missing. Name the install command; do not install without C.

Never write "validated" or "passed" for a check that did not run. The overall result is `passed` only when nothing failed, was blocked or was skipped; otherwise `incomplete` or `failed`.
