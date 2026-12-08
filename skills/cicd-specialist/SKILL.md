---
name: cicd-specialist
description: Generates or updates CI/CD pipelines for GitHub Actions (.github/workflows) or Azure DevOps (azure-pipelines.yml), and GitLab CI, from the app's real build and test commands and the selected deployment service — build, test, quality and security scan, Docker build and publish only when containers are used, IaC validation, per-environment deploy with approval gates, post-deploy verification, OIDC cloud login without stored keys. Use for any pipeline work in a master-devops-agent plan.
argument-hint: "[plan path]"
---

# CI/CD specialist

Workflow: `${CLAUDE_PLUGIN_ROOT}/workflows/cicd-generation.md`.

## Steps

1. Inputs: plan (platform, services, commands, registry, service, environments, approval gates, auth), client `cicd-standards.md`, existing pipelines in the repo.
2. Existing pipeline for this app? Update it; keep job names and triggers unless they are the problem. Do not add a second workflow that deploys the same thing.
3. Choose stages from the app (table in the workflow doc). No Docker stages for code-deploy services (App Service code, Functions, Lambda zip, App Engine, VMs with scripts). No Kubernetes steps unless the service is AKS/EKS/GKE.
4. Start from the closest asset and adapt:
   - [assets/github-actions-container.yml](assets/github-actions-container.yml) + [assets/github-actions-deploy-env.yml](assets/github-actions-deploy-env.yml) — test → image build/push → reusable deploy called once per environment (dev → qa → staging → prod; Container Apps example; swap the deploy step per service). Drop environments the plan does not have.
   - [assets/github-actions-code-deploy.yml](assets/github-actions-code-deploy.yml) — test → package → deploy code (App Service example)
   - [assets/azure-pipelines-container.yml](assets/azure-pipelines-container.yml) — stages with deployment jobs and environments
   Deploy commands per service: `az containerapp update`, `az webapp deploy`, `func azure functionapp publish`, `aws ecs update-service` / `aws ecs deploy`, `aws lambda update-function-code`, `gcloud run deploy`, `helm upgrade --install` (AKS/EKS/GKE). These run in the pipeline, not on this machine.
5. Networking: if the plan's exposure is private (internal ingress, private registry or private endpoints), GitHub-hosted runners cannot reach the registry or the app. Keep `runs-on: ${{ vars.BUILD_RUNNER || 'ubuntu-latest' }}` / `vars.DEPLOY_RUNNER` from the template and tell the user to point them at self-hosted runners (or a runner group) inside or peered to the VNet. If you must write literal custom labels, also write `.github/actionlint.yaml` (`self-hosted-runner: labels: [...]`) and include it in the D scope, or actionlint fails on unknown labels. The smoke test must run on a runner that can reach the internal URL.
6. Security: least-privilege `permissions`, OIDC (`id-token: write` + azure/login, aws-actions/configure-aws-credentials, google-github-actions/auth; Azure DevOps workload identity federation service connection). Secrets by name from the platform store. Pin actions as the client's `cicd.action_pinning` says: `sha` → full 40-char commit SHA with the tag in a comment (`uses: actions/checkout@<sha> # v4.4.0`; look the SHA up with `git ls-remote https://github.com/<owner>/<repo> refs/tags/<tag>^{}`); `tag` or unset → version tags allowed. The validator fails tag pins when the client requires SHAs.
7. Gates: every deploy job depends on the test job; prod uses an environment with required reviewers (`environment: prod` in GitHub; Azure DevOps Environment approvals). Concurrency: top-level `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` (never cancel a run on main mid-deploy) and a per-environment deploy group with `cancel-in-progress: false`. Prefer one reusable deploy workflow (`on: workflow_call`) over copy-pasted deploy jobs; the gate rules check the caller's `needs` chain.
8. Post-deploy: a smoke test against the health endpoint; fail the job if it fails.
9. External skills, only if approved: `devops-skills:github-actions-generator` / `-validator`, `devops-skills:azure-pipelines-generator` / `-validator`, `devops-skills:gitlab-ci-generator`.
10. Hand over to validation-specialist (actionlint + gate rules, or Azure Pipelines structure rules).

Tell the user what must exist before the first run (federated credential / service connection, environment protection rules, repository variables) — as a checklist, with names, never values.
