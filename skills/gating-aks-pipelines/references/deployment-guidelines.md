# Deployment guidelines

## Pipeline design

- **One workflow, `ci-cd.yml`, gated end to end:** `lint` + `plan` → `test` (matrix, one job
  per changed service) → `build` (image, scan, push on main) → `deploy-dev` (push to main) or
  `promote` (manual dispatch). Every deploy job depends on `test` through `needs:`, and every
  deploy job waits for a GitHub environment. This is what the gate check enforces, twice:
  when the skill generates the workflow, and in the pipeline's own `lint` job on every push
  and PR, so a later hand edit that drops a `needs:` line fails CI.
- **One matrix, not one workflow per service.** Services are listed in `deploy/services.json`,
  so adding a service means adding one JSON entry.
- **Change detection:** `plan.py` tests and builds a service only when its path, its
  `watch_paths` or a global `shared_paths` entry changed. Dispatching with environment `none`
  rebuilds every service.
- **Image tag** = the last commit (12 characters) that touched the service. Unchanged services
  keep their tag, so a release can deploy the full set at any commit without rebuilding.
- **Build once, promote everywhere:** `promote` never builds; it re-runs the tests, then
  releases the images that already exist in ACR. This assumes one ACR shared across
  environments; with one ACR per environment, add an `az acr import` step before the release.
- **Order:** install, lint, build, unit tests, code quality, dependency scan (test job); image
  build, image scan (report, then gate), push on main (build job); release (deploy jobs).

## Environments and approvals

| Env | Trigger | Approval | Values |
|---|---|---|---|
| dev | `deploy-dev` job on every push to main, after test and build | optional reviewers | `<svc>.dev.yaml`: 1 replica, debug logs |
| sit | `promote` job, workflow_dispatch with environment `sit` | Required reviewers | `<svc>.sit.yaml` |
| uat | `promote` job, environment `uat` | Required reviewers | `<svc>.uat.yaml`: HPA on |
| prod | `promote` job, environment `prod` | Required reviewers + `main`-only deployment branch policy | `<svc>.prod.yaml`: 3+ replicas, PDB 2, zone spread |

Required reviewers are configured in GitHub, not in YAML (Settings > Environments, or
the API below). Run this only with the user's approval:

```bash
gh api -X PUT repos/<org>/<repo>/environments/prod \
  -F wait_timer=0 \
  -f 'reviewers[][type]=Team' -F 'reviewers[][id]=<team-id>' \
  -F 'deployment_branch_policy[protected_branches]=true' \
  -F 'deployment_branch_policy[custom_branch_policies]=false'
```

## Repository layout

Everything the skill adds to the application repo lives in two places, plus one
Dockerfile and `.dockerignore` per service directory:

```
.github/workflows/        ci-cd.yml, codeql.yml   (GitHub requires this location)
deploy/
  chart/                  one Helm chart for all services (Chart.yaml, values.yaml, templates/)
  values/                 <service>.yaml + <service>.<env>.yaml   (e.g. orders-api.dev.yaml)
  services.json           service list and build commands used by CI/CD
  plan.py                 picks changed services and image tags
  release.sh              Helm rolling release, called by the deploy-dev and promote jobs
  check_gate.py           the gate check; the lint job runs it on ci-cd.yml every push and PR
  security-policy.yaml    severity thresholds
.aks-cicd/                local only, git-ignored: state.yaml, inventory.json, aks-<env>.env,
                          validation-<env>.md, logs/
```

Service names are DNS labels (no dots), so `<service>.<env>.yaml` is unambiguous.

## Helm conventions

- One generic chart (`deploy/chart`) and one release per service. The
  release name is the service name, and the Deployment and Service take the same name,
  so `http://<service>` works inside the namespace.
- Layered values: chart defaults, then `values/<svc>.yaml`, then `values/<svc>.<env>.yaml`,
  then pipeline `--set image.registry/repository/tag`.
- Rolling update with `maxUnavailable: 0` and `maxSurge: 25%`. Readiness gates traffic.
  The startup probe protects slow starters.
- NetworkPolicy allows ingress only from the releases in `allowFromReleases` (from the
  dependency graph) and from the ingress controller namespace (AKS app routing uses
  `app-routing-system`). With nothing listed, all ingress is denied, which is correct
  for internal-only workers.
- Ingress class depends on the cluster: `webapprouting.kubernetes.azure.com` (app routing
  add-on), `nginx`, or `azure-application-gateway`. Use what Step 1/2 found and ask if unknown.

## Deploy and rollback

- `deploy/release.sh` uses `helm upgrade --install --wait --atomic`. A failed rollout automatically rolls
  that release back to its previous revision.
- Local `scripts/deploy.sh` doesn't use `--atomic` by default (pass `--auto-rollback`),
  so a failed rollout can be inspected first. It prints the rollback command.
- Manual rollback: `helm history <svc> -n <ns>`, then `helm rollback <svc> <rev> -n <ns> --wait`.
- Redeploying an earlier version through the pipeline: run `ci-cd.yml` (workflow_dispatch) on the older tag or branch, with that environment.
- Never run `helm uninstall`, `kubectl delete` on shared resources, or namespace changes
  without explicit approval. The guard hook blocks them.

## Post-deployment checks and common failures

| Symptom | Likely cause | Look at |
|---|---|---|
| ImagePullBackOff | Kubelet has no AcrPull, or the tag is missing | ACR002 / IMG001 in access check |
| CrashLoopBackOff | Missing env or secret, wrong start command, read-only FS write | `kubectl logs --previous`, `tmpDirs` |
| Ready 0/N, probe failures | Wrong health path or port | `probes.path`, `containerPort` |
| CreateContainerConfigError | Secret or ConfigMap missing; Key Vault object name wrong | `kubectl describe pod`, SecretProviderClass events |
| Pending pods | Quota or capacity | `kubectl describe resourcequota`, node resources |
| Service has no endpoints | Selector or readiness | Pod labels, readiness probe |
| Inter-service timeout | NetworkPolicy allow-list | `networkPolicy.allowFromReleases` on the callee |

## Optional hard guard (Claude Code hook)

`scripts/guard-command.sh` blocks infrastructure-changing commands (`az aks create/delete/scale`,
`az group delete`, `terraform apply`, `kubectl delete namespace`, `helm uninstall` and similar)
before they run. It is not installed automatically, because a hook applies to every session.
To enable it, add to `~/.claude/settings.json` (path from `claude plugin list`):

```json
{ "hooks": { "PreToolUse": [ { "matcher": "Bash",
  "hooks": [ { "type": "command", "command": "<skill-dir>/scripts/guard-command.sh" } ] } ] } }
```
