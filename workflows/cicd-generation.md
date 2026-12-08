# CI/CD generation workflow

1. Read the plan: platform, services, build/test commands, registry, deployment service, environments, approval gates.
2. Choose stages from the app, not a fixed list:

| Stage | Include when |
|---|---|
| checkout, dependencies, build | always (build only if there is a build command) |
| unit-test | a test command exists (if none, add a placeholder step that fails loudly and tell the user) |
| quality-security-scan | always (lint + dependency/secret scan; image scan when containers) |
| docker-build, image-publish | the service runs containers |
| infra-validate / infra-plan | IaC is part of the repo |
| deploy | per environment, needs test stage; prod behind an approval gate |
| post-deploy-verify | always for deploy stages (health endpoint or smoke test) |

3. Platform specifics:
   - GitHub Actions: `.github/workflows/<name>.yml`, `permissions:` least privilege, `id-token: write` for OIDC, `environment:` for approvals, actions pinned to tags or SHAs, `concurrency` per environment.
   - Azure Pipelines: `azure-pipelines.yml`, stages with `dependsOn`, `deployment` jobs with `environment:` for approvals, service connections using workload identity federation.
4. No cloud keys in the pipeline. Secrets come from the platform's secret store by name.
5. Validate with `validate_artifacts.py` (actionlint + gate rules, or Azure Pipelines structure rules).
