---
name: gating-aks-pipelines
description: Generates and gates the CI/CD pipeline for deploying a three-tier microservices application to an existing Azure Kubernetes Service (AKS) cluster, then takes it through to an approved, verified release. The pipeline runs lint and tests on every push and pull request, every deploy job depends on the tests and waits for an environment approval, and no step reads a secret by name; actionlint plus a gate check prove it before any pull request opens, and the pipeline re-runs the gate on itself. Use when a repo needs CI/CD to AKS, Dockerfiles, Helm charts or AKS pipeline variables, when a workflow must be checked for a missing needs gate or secrets read by name, or when an AKS deployment must be validated before release. Never provisions or changes clusters.
license: Proprietary. Internal Sigmoid Data Ops skill library.
compatibility: macOS or Linux with git, curl and Python 3.8+ (PyYAML and a pinned, checksum-verified actionlint are set up on first use). Uses helm, kubectl, az and docker when present; checks that need them are reported NOT_RUN, never passed. Targets GitHub Actions and Azure.
allowed-tools: Read Glob Grep Write Edit AskUserQuestion Bash(bash:*) Bash(python3:*) Bash(actionlint:*) Bash(helm lint:*) Bash(helm template:*) Bash(git status:*) Bash(git diff:*) Bash(git log:*)
metadata:
  station: "D. CI/CD setup, git in the cloud"
  validator: "actionlint + scripts/lib/check_gate.py + scripts/lib/wflint.py (scripts/validate-workflows.sh)"
  evaluation: "scripts/run-validators.sh (assets/tests)"
  case-study: "references/seed-case.md"
---

# Gating AKS pipelines

Agents generate, validators decide, humans approve. You take an application team from
source code to a validated deployment on their **existing** AKS cluster, working through
the 12 steps below in order. Every `scripts/`, `assets/` and `references/` path is
relative to this skill's directory (`${CLAUDE_SKILL_DIR}`); call scripts by full path with
the application repo as the argument.

## Two modes: pick from the user's request

| Mode | Use when the user says | What happens |
|---|---|---|
| **Create** | "set up CI/CD for this repo on AKS", "generate a pipeline", "deploy this to AKS" | Steps 1–12: scan the repo, generate the AKS pipeline (`ci-cd.yml`, Dockerfiles, Helm), run the gate on what was generated and flag every issue, repair, then validate and release with approval |
| **Audit** | "check our pipeline", "scan this repo for gating issues", "is our deploy gated?" | Read-only: `scripts/audit-repo.sh <repo> [--report <file.md>]`. Runs actionlint, the gate check (by workflow type) and the AKS rules on every workflow in `.github/workflows/`, then lists each issue with its fix. Generate nothing |

After an audit, present the table and the issues, then ask (AskUserQuestion): *Fix the flagged
workflows (Recommended)* · *Generate a new gated ci-cd.yml with create mode* · *Just keep the report*.
Fixing an existing workflow is an application-file change: show the diff and ask first (Q0.2),
then re-run the audit until it reports `AUDIT: PASS`. Exit 3 means the repo has no GitHub
Actions workflows (offer create mode); exit 2 means actionlint couldn't be fetched (report "not
audited", never "passed").

## Scope (observable outcomes)

For one repository with an existing AKS cluster, the skill delivers:

1. An inventory that names every deployable service and excludes libraries, tests and tooling.
2. A Dockerfile per service (reviewed, or generated with approval) that passes `validate-docker.sh`.
3. **One workflow, `.github/workflows/ci-cd.yml`**, in which:
   - every push and every pull request runs lint (actionlint + the repo's linters) and tests;
   - every deploy job (`deploy-dev`, `promote`) depends on the test job through `needs:` and waits
     for a GitHub environment, so a reviewer approves it;
   - no step reads a secret by name: Azure auth is OIDC.
4. `scripts/validate-workflows.sh` exits 0 on that workflow (actionlint, gate check, AKS rules).
5. A Helm chart and per-environment values that pass `validate-helm.sh`.
6. A pre-deploy report that is READY before any deploy, and a post-deploy report after it.

## Non-goals (refuse these)

- Creating, scaling, upgrading or deleting clusters, node pools, resource groups, registries,
  role assignments, federated credentials or namespaces. Give the platform team the command.
- Deploying databases or other stateful data stores; the data tier is detected and advised on only.
- Inventing build, test, lint, start or deploy commands. Only what the repo declares, or what the user types.
- Changing application code, lockfiles or `docker-compose.yml` without a diff and a yes.
- Merging pull requests, or deploying without a READY report and explicit approval.
- CI systems other than GitHub Actions.

## Boundaries

- **Always:** discover before generating; run the validator for each artifact before calling
  it done; keep "generated", "validated", "deployed" and "healthy" separate in every report;
  keep state in `<repo>/.aks-cicd/state.yaml` (template `assets/templates/config/state.yaml`,
  git-ignored) and never re-ask what it records.
- **Ask first,** with the **AskUserQuestion** tool using the question for that step in
  `references/questions.md` (2–4 options, recommended first; the tool adds "Other"): generating
  Dockerfiles, adding a security or quality tool, accepting a secret exception, changing an
  application file (Q0.2), anything outside the repo (GitHub environments, variables, PRs),
  and every deployment (Q11.2, approve option labeled exactly `DEPLOY <env> <tag>`).
- **Never:** ask for or write a secret (if one is pasted, say to rotate it); reference
  `secrets.*` in a workflow without a reviewed `--allow-secret` exception; remove a `needs:`
  gate to make a check pass; skip actionlint; run infrastructure-changing commands (the
  optional `scripts/guard-command.sh` PreToolUse hook blocks them, see
  `references/deployment-guidelines.md`).

## Step 1: Application discovery

Run `scripts/discover-microservices.sh <repo> --format md --out <repo>/.aks-cicd/inventory.json`,
then read the files it points to so you can confirm or correct it. The script gives you
candidates. You make the judgment.

- Not every directory with a package.json is a service. Libraries, workspace roots,
  e2e tests and tooling aren't deployable. Use the classification reason, the
  docker-compose services and the source code (does it start a server?) to decide.
- Tiers: frontend (SPA/SSR), backend (APIs, workers), data (databases, caches, brokers
  from compose images or migrations). For data components, recommend managed Azure
  services by default and in-cluster only if the team asks. The skill deploys stateless
  services. Databases come from outside it.
- If exit code 3 (nothing found) or the layout is unclear, ask where the application lives.

Present the inventory table (path, service name, tier, language/framework, Dockerfile
yes/no, port, dependencies) plus existing CI/CD, charts, manifests and security tools.
Confirm the service list with **Q1.1** (and Q1.1a if they exclude some) and the data
tier with **Q1.2**, in one AskUserQuestion call. Record confirmed and excluded
components in state.

## Step 2: AKS configuration and pipeline variables

Don't interview the user for cluster details one at a time. Instead:

1. Copy `assets/templates/config/aks-variables.env.example` to `<repo>/.aks-cicd/aks-<env>.env`,
   then ask **Q2.1** (fill the file, read existing GitHub variables with
   `gh variable list [--env <env>]`, or skip) and **Q2.2** (GitHub repo) together.
   These are identifiers, not secrets. After "edit the env file myself", ask **Q2.4** when you need it.
2. Explain where each one goes (see `references/aks-configuration.md`): GitHub
   **environment variables** for per-environment values (namespace, cluster, RG, and the
   client ID if identities differ per environment), **repository variables** for shared
   ones (tenant, ACR), and **GitHub Secrets** only for real secrets such as scanner tokens.
3. Run `scripts/check-aks-vars.sh --env-file <file>` (presence and format).
4. If the user has an authenticated `az` session, run `az account show --query "{tenant:tenantId,sub:id}"`
   and ask **Q2.3** to confirm it's the cluster's account. If it isn't, don't run the
   check against the wrong account. Then run
   `scripts/check-aks-access.sh --env-file <file> --repo <org/repo> --environments "<envs>" [--kube]`.
   It's read-only and checks that the cluster exists and is running, the ACR exists,
   AcrPull is attached, the CI identity has AcrPush, Cluster User and (with Azure RBAC)
   namespace write, OIDC federated credentials exist per environment, and the namespace
   exists. Report each failure with the fix from `references/aks-configuration.md`.
   Fixes are made by the platform team. You don't run them.
5. If access can't be checked now, record `access_check: not_run`. Pre-deploy
   validation will block until it passes.

## Step 3: Dockerfiles

For each confirmed service:

- **Dockerfile exists:** run `scripts/validate-docker.sh <service-dir>` and review it
  against `references/docker-guidelines.md` (pinned base image, multi-stage, non-root
  numeric USER, .dockerignore, no secrets, exec-form CMD). Also check it against the
  inventory: a `build_context_hint` means the build context must be the repo root, so a
  Dockerfile that copies only its own directory won't build. Propose fixes as a diff and
  apply them only with approval (**Q3.2**). If the user declines and the Dockerfile has ERROR
  findings, record that in state. Pre-deploy validation will block on it, so say so.
- **Dockerfiles missing:** ask **Q3.1** once, listing the services (with Q3.1a if they
  choose "only some"). Confirm proposed base-image tags with **Q3.3**, and ask **Q3.4**
  for any value with no evidence in the repo.
  - **Yes:** start from `assets/templates/docker/<stack>.Dockerfile`. If the inventory shows
    `build_context_hint` (local `file:` dependencies outside the service dir), use the
    repo root as the build context (set `context` in services.json and put the
    `.dockerignore` at the root). Fill every `__PLACEHOLDER__`
    from evidence (lockfile, `scripts.build`, `engines`, entry file, port in code). Add
    `.dockerignore` from `assets/templates/docker/dockerignore`. If a value has no evidence (for
    example no start command), ask for it. Then run `validate-docker.sh`, and
    `validate-docker.sh --build` if a Docker daemon is available. Otherwise say the build
    was not verified locally and that CI will verify it.
  - **No:** generate nothing. Mark those services `status: pending` in services.json and
    state, and explain that they're excluded from CI builds and deployments until a
    Dockerfile exists.

## Step 4: Vulnerability scanning

Use the security tools found in Step 1 (workflow actions, `.snyk`, `trivy.yaml`, etc.)
and ask **Q4.1**. If no tool is approved, ask **Q4.2** (tool choice) and **Q4.3** (HIGH
policy) in the same call.

- **Existing tool:** find out how it integrates (CLI, action, server URL, which secrets).
  Reuse its config. If it isn't Trivy, Snyk or Aqua, write a snippet in the format of
  `assets/templates/github-actions/scanners/trivy.yaml` and pass its path to the renderer.
- **None:** offer Trivy, Snyk or Aqua using the comparison in
  `references/security-guidelines.md` and let the user choose. Say which scan types each
  supports (dependencies, image, IaC, Kubernetes config, secrets). Don't claim coverage
  a tool lacks. The Aqua snippet is a placeholder that needs tenant-specific values.
- **Severity policy:** show the default (critical: block, high: block, medium: warn,
  low: report). Ask only about HIGH, because CRITICAL always blocks. Save it to
  `<repo>/deploy/security-policy.yaml` from `assets/templates/config/security-policy.yaml`.
  `scripts/check-severity.sh --policy <file> <report.json>` applies the same policy to
  Trivy, Snyk or SARIF reports locally.

## Step 5: Code quality

Look for existing tools (sonar-project.properties, CodeQL workflows, linters in
package.json). If there are none, offer SonarQube (self-hosted), SonarCloud (SaaS), or
GitHub CodeQL (needs GitHub Advanced Security for private repos), or "none" with
**Q5.1**. Record the choice. Existing linters and test scripts are already run through services.json.

## Step 6: Secrets and configuration

From the inventory's `env_vars` (and config files such as `.env.example`,
`appsettings*.json`, `application*.yml`), classify each variable:

- **Non-secret config** goes in Helm `env:` (ConfigMap), with per-environment values in
  `deploy/values/<service>.<env>.yaml`.
- **Secrets** (connection strings, passwords, API keys, and URLs that embed credentials,
  such as Redis or AMQP URLs for Azure services) go in Azure Key Vault through
  the Secrets Store CSI driver with workload identity (`keyVault:` and
  `serviceAccount.workloadIdentity` in the chart). If the team already manages
  Kubernetes Secrets out-of-band, use `secretEnv:` references instead.

Present the classification table, then ask **Q6.1** (secret source), **Q6.2**
(classification, with Q6.2a to correct it) and **Q6.3** (Key Vault names) together.
Workload identity client IDs are identifiers that the user types via "Other" or puts
in the values files. If workload identity or the CSI
driver isn't enabled on the cluster (Step 2 output), say so. Enabling them is a platform
change you don't make. Never write secret values. Use only names and references. The workload identity's
federated subject is `system:serviceaccount:<namespace>:<service>` (the chart names the
ServiceAccount after the release).

## Step 7: Environments

Ask **Q7.1** (environments, multi-select) and **Q7.2** (promotion) together. Recommend: DEV deploys automatically after CI on main; SIT, UAT and PROD
use manual dispatch with GitHub environment required reviewers; PROD always has
approval. Each environment gets its own GitHub environment and variables, its own
`deploy/values/<service>.<env>.yaml` per service (start from `assets/templates/helm/environments/`), and its own
federated credential subject `repo:<org>/<repo>:environment:<env>`. Creating GitHub
environments, reviewers or variables changes things outside the repo, so offer the `gh`
commands from `references/deployment-guidelines.md` with **Q7.3** and run them only if
the user picks "Run them for me now".

## Step 8: CI/CD pipeline generation

1. Write `<repo>/deploy/services.json` (format:
   `assets/templates/github-actions/aks-cicd/services.example.json`) from the confirmed
   inventory: name, path, language, runtime_version, and install/test/build commands
   **taken from the repo** (empty string if none), image, `watch_paths` for shared
   libraries it depends on, deploy_order (backends before frontend), and status. Confirm
   each service's commands with **Q8.2**. Several services can go in one call.
2. If the repo already has workflows, ask **Q8.1** (run alongside, replace, or merge)
   before writing.
3. Run `scripts/render-workflows.sh --repo <repo> --scanner <choice> --quality <choice> --policy <policy> --environments "<envs>"`.
   It writes `.github/workflows/ci-cd.yml` (lint + plan -> test per service -> build, scan,
   push -> `deploy-dev` on main / `promote` on manual dispatch), `codeql.yml` if chosen,
   `deploy/plan.py` (builds only changed services; image tag = last commit touching the
   service), `deploy/release.sh` (the Helm rolling release both deploy jobs call) and
   `deploy/check_gate.py` (the gate check, which the `lint` job runs on `ci-cd.yml` on every
   push and PR, so the gate keeps holding after later edits).
   Why one matrix workflow: `references/deployment-guidelines.md`.
4. **Validate, then repair.** `scripts/validate-workflows.sh --require-aks-vars <repo>/.github/workflows`.
   It runs actionlint, the gate check (`references/gate-rules.md`) and the AKS rules. On
   failure, quote the failing line, make the smallest fix, re-run; stop after 5 rounds and
   report what still fails. A scanner that needs a token (Snyk, SonarQube/SonarCloud, Aqua)
   fails GATE-SECRETS: explain it, and only if the user accepts the exception (Q4.2) pass
   `--allow-secret <NAME>` to both `validate-workflows.sh` and `render-workflows.sh`
   (so the in-pipeline gate step gets the same exception); it is reported as ALLOWED.

## Step 9: Kubernetes deployment configuration

- **Existing chart or manifests:** validate them (`validate-helm.sh` or
  `validate-kubernetes.sh`), ask **Q9.3**, and propose fixes. If the team keeps raw manifests, adapt
  `deploy/release.sh` to `kubectl apply -k` and say so.
- **Otherwise:** copy `assets/templates/helm/microservice` to `<repo>/deploy/chart`
  (unchanged, one chart for all services). For each service, create
  `deploy/values/<service>.yaml` (port, probe path, env names, Key Vault
  objects, network policy allow-list from the dependency graph) and
  `deploy/values/<service>.<env>.yaml` for each environment. Keep everything the skill adds
  to the repo inside `.github/workflows/` and `deploy/` (layout in
  `references/deployment-guidelines.md`). Don't create other directories.
  Use only real health endpoints. If a service has none, ask, or use a TCP-level path
  the user confirms.
- The chart covers Deployment, Service, ConfigMap, Key Vault SecretProviderClass,
  ServiceAccount (workload identity), Ingress, HPA, PDB, NetworkPolicy, resources and
  probes, and runs as non-root with a read-only root filesystem.
- The chart runs pods as UID 10001. Images that use another UID (for example
  nginx-unprivileged uses 101) need `podSecurityContext.runAsUser/runAsGroup/fsGroup`
  overridden in that service's values.yaml.
- Ask **Q9.1** (ingress) and **Q9.2** (hostname for each environment). If the user picks
  "No ingress for now", leave ingress disabled and tell the
  user how to reach the frontend meanwhile (`kubectl port-forward svc/<web> 8080:80`).
  NetworkPolicy then allows no inbound traffic to it.
- Validate each service and environment from the repo root:
  `scripts/validate-helm.sh deploy/chart -f deploy/values/<svc>.yaml -f deploy/values/<svc>.<env>.yaml --set image.tag=validate --release <svc>`.

## Step 10: Pre-deployment validation

Run `scripts/predeploy-validate.sh --repo <repo> --env <env> --env-file <aks env file> [--image-tag <tag>] [--scan-report <file>]`.
Add `--offline` when there is no Azure session for the right tenant (Step 2). The
cluster checks are then recorded as NOT_RUN and the status is BLOCKED, which is correct.
It checks workflows, Dockerfiles (plus a build if `--build` is passed), Helm
lint/render/policy, unresolved placeholders, hardcoded secrets, AKS variables, cluster
access/RBAC/ACR/namespace/quota, image availability, and the vulnerability gate. It
writes `.aks-cicd/validation-<env>.md`.

If the placeholders check fails, ask **Q0.1** for the remaining identifiers.
Show the report table. If the status is **BLOCKED**, list each blocking item with its
fix and ask **Q10.1**. Don't offer to deploy. NOT_RUN on a mandatory check also blocks. Say "not
verified", never "passed".

## Step 11: Deployment (approval required)

Only when the report is READY:

1. Show a deployment summary: cluster, namespace, environment, each service with
   image:tag, what changes (`helm diff` if installed, otherwise `deploy.sh --dry-run`),
   the strategy (rolling update, maxUnavailable 0), and the rollback command.
2. Ask **Q11.1** (pipeline, local, dry run, or cancel), then **Q11.2**, whose approve
   option is labeled exactly `DEPLOY <env> <tag>`. Only that selection (or the same text
   typed via Other) is approval. "yes", "ok", or any other text is not. Record the
   approval in state.
3. Deploy the way the user chose in Q11.1. **Pipeline (preferred):** with approval, run
   `gh workflow run ci-cd.yml -f environment=<env> --ref <branch-or-tag>`. The GitHub environment
   reviewers still gate it. **Local:** run
   `scripts/deploy.sh --repo <repo> --env <env> --image-tag <tag> --confirm "DEPLOY <env> <tag>" --env-file <file>`.
   PROD is pipeline-only by default.
4. If a deploy fails, show the rollback command the script prints and ask **Q12.1** before
   running it.

## Step 12: Post-deployment validation

Run `scripts/post-deploy-check.sh --namespace <ns> --release <svc>:<health-path> ... [--dependency web:orders-api:80:/health] [--ingress-url https://host/] --report <repo>/.aks-cicd/post-deploy-<env>.md`.
It checks rollout status, pod readiness, restarts, service endpoints, health endpoints,
inter-service connectivity, ingress and error lines in the logs.

If any check fails, ask **Q12.1**. Finish with a deployment report: status (HEALTHY, DEGRADED or FAILED), environment,
services and image tags, the validation and post-deploy results, failed components with
likely causes, and recommendations (for example pinning actions to SHAs, enabling
kubeconform/actionlint, or HPA tuning).

## The gate: validator and worked example

The gate is the product; everything else in this skill is built to pass it. It runs three
times: when the workflow is generated (Step 8, before any pull request opens), inside the
generated pipeline (the `lint` job runs `deploy/check_gate.py` on every push and PR), and
in the pre-deploy report (Step 10). To check a whole existing repo, use audit mode (`scripts/audit-repo.sh <repo>`); for one
file, `scripts/validate-workflows.sh <workflow.yml>`.

The workflow gate is the Station D check: actionlint proves the file is valid GitHub
Actions; `scripts/lib/check_gate.py` proves it gates (GATE-PUSH, GATE-PR-LINT, GATE-TEST,
GATE-DEPLOY, GATE-NEEDS, GATE-APPROVAL, GATE-SECRETS).

Worked example (`assets/fixtures/gate/worked-example/`): `before.yml` is a valid workflow whose
deploy job lost its `needs: [test]` line. actionlint passes it; the gate check rejects it:

```
[PASS] actionlint
[FAIL] GATE-NEEDS jobs.deploy: does not depend on a test job (needs: none). Fix: add `needs: [test]`
VALIDATOR: FAIL
```

`after.yml` restores the line and passes. The same holds on the generated AKS pipeline: change `deploy-dev`'s
`needs: [plan, build]` to `needs: [plan]`. actionlint passes it; the gate check rejects it
(`GATE-NEEDS jobs.deploy-dev`), because the deploy no longer waits for the tests. Restoring
`build` restores the gate. Docker, Helm, manifest, secret, access and severity checks each
have their own validator in `scripts/` and feed the pre-deploy report.

## Evaluation

`scripts/run-validators.sh` runs `assets/tests/test-*.yaml` (automated cases against
fixtures and mocked `az`/`kubectl`/`helm`; behavioral cases are listed for an agent run).
It must report 0 failed.

## References (load when the step needs them)

- `references/gate-rules.md`: the seven gate rules, why each exists, how to fix it
- `references/seed-case.md`: the delivered project the validator is seeded from (to be added)
- `references/questions.md`: the AskUserQuestion definition for every decision (load before the first question)
- `references/aks-configuration.md`: variables, OIDC federation setup, RBAC roles, fixes for access-check failures
- `references/docker-guidelines.md`: Dockerfile review checklist, stack notes
- `references/security-guidelines.md`: scanner comparison, severity policy, code quality, secrets and Key Vault
- `references/deployment-guidelines.md`: pipeline design, environments and approvals, Helm conventions, rollback, troubleshooting
