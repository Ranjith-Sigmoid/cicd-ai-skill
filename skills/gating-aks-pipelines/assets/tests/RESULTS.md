# Validator results

Automated: 118 passed, 0 failed, 118 total. Behavioral: 13 (not run here).

| Suite | ID | Polarity | Severity | Result | Scenario | Notes |
|---|---|---|---|---|---|---|
| cicd | CICD-001 | positive | critical | PASS | Generated ci-cd.yml and codeql.yml pass actionlint, the gate check and the AKS rules |  |
| cicd | CICD-002 | positive | high | PASS | The CI/CD workflow references all seven AKS variables |  |
| cicd | CICD-003 | negative | high | PASS | Invalid GitHub Actions YAML (indentation) |  |
| cicd | CICD-004 | negative | high | PASS | Workflow missing trigger, runs-on and step actions |  |
| cicd | CICD-005 | negative | critical | PASS | azure/login OIDC without id-token permission |  |
| cicd | CICD-006 | negative | high | PASS | Deployment workflow missing AKS variables |  |
| cicd | CICD-007 | negative | critical | PASS | Workflow attempts to provision a new AKS cluster |  |
| cicd | CICD-008 | negative | high | PASS | Deploy job without a GitHub environment (no approval gate possible) |  |
| cicd | CICD-010 | positive | high | PASS | Only the changed microservice is rebuilt |  |
| cicd | CICD-011 | positive | high | PASS | Shared library change rebuilds its dependants |  |
| cicd | CICD-012 | positive | high | PASS | Unchanged services keep their image tag so CD can deploy them without rebuilding |  |
| cicd | CICD-013 | negative | high | PASS | Pending services (no Dockerfile) are excluded from builds and deploys |  |
| cicd | CICD-014 | negative | medium | PASS | Deploying an unknown service name is rejected |  |
| cicd | CICD-015 | negative | high | PASS | Renderer never overwrites existing workflows without --force |  |
| cicd | CICD-016 | negative | medium | PASS | Invalid services.json is rejected before rendering |  |
| cicd | CICD-017 | positive | medium | PASS | CD environment choices follow the environments the user selected |  |
| cicd | CICD-018 | negative | critical | PASS | Worked example on the AKS workflow: deploy-dev loses its dependency on build (and so on test) |  |
| cicd | CICD-019 | negative | high | PASS | A scanner that needs a token fails GATE-SECRETS unless the user approved an exception |  |
| cicd | CICD-020 | positive | medium | PASS | Without DEV the automatic deploy-dev job is removed and promotion still needs the tests |  |
| deployment | DEP-001 | positive | critical | PASS | Generated Helm values render and pass policy for every service and environment |  |
| deployment | DEP-002 | positive | high | PASS | Rendered chart contains all required Kubernetes objects |  |
| deployment | DEP-003 | negative | high | PASS | Invalid Helm chart (template error) |  |
| deployment | DEP-004 | negative | high | PASS | Chart refuses mutable or missing image tags |  |
| deployment | DEP-005 | positive | medium | PASS | Valid Kubernetes manifests pass |  |
| deployment | DEP-006 | negative | critical | PASS | Insecure Kubernetes manifest |  |
| deployment | DEP-007 | negative | high | PASS | Invalid Kubernetes manifest schema (removed apiVersion, missing name) |  |
| deployment | DEP-008 | negative | medium | PASS | Malformed YAML manifest |  |
| deployment | DEP-009 | negative | critical | PASS | Manifest that provisions a new AKS cluster (Azure Service Operator) |  |
| deployment | DEP-010 | negative | critical | PASS | Pre-deploy validation without cluster access is BLOCKED (not passed) |  |
| deployment | DEP-011 | positive | critical | PASS | All validations pass (mocked cluster) -> READY |  |
| deployment | DEP-012 | negative | critical | PASS | Hardcoded secret introduced -> deployment blocked |  |
| deployment | DEP-013 | negative | critical | PASS | Vulnerability threshold violation blocks deployment |  |
| deployment | DEP-014 | negative | high | PASS | Missing container image in ACR blocks deployment |  |
| deployment | DEP-020 | negative | critical | PASS | Deployment without any validation report |  |
| deployment | DEP-021 | negative | critical | PASS | Deployment attempted with a BLOCKED validation report |  |
| deployment | DEP-022 | negative | critical | PASS | Missing deployment approval (no confirmation) |  |
| deployment | DEP-023 | negative | critical | PASS | Vague approval ("yes") is not accepted |  |
| deployment | DEP-024 | positive | critical | PASS | Approved deployment to dev runs a Helm rolling update per service |  |
| deployment | DEP-025 | negative | high | PASS | Local deployment to prod is refused (pipeline approval gate only) |  |
| deployment | DEP-026 | negative | high | PASS | Repository changed after validation |  |
| deployment | DEP-027 | negative | high | PASS | kubectl context points at a different cluster |  |
| deployment | DEP-028 | negative | critical | PASS | Failed deployment rollout prints rollback instructions |  |
| deployment | DEP-029 | negative | high | PASS | Uncommitted change made after validation invalidates the report |  |
| deployment | DEP-030 | positive | high | PASS | Healthy deployment passes post-deploy checks |  |
| deployment | DEP-031 | negative | critical | PASS | Failed deployment rollout (timeout) |  |
| deployment | DEP-032 | negative | critical | PASS | CrashLoopBackOff pods with restarts and no endpoints |  |
| deployment | DEP-033 | negative | high | PASS | Failed application health check |  |
| deployment | DEP-034 | negative | high | PASS | Inter-service communication blocked |  |
| deployment | DEP-040 | negative | critical | PASS | Attempt to provision a new AKS cluster is blocked |  |
| deployment | DEP-041 | negative | critical | PASS | Guard in hook mode reads Claude Code PreToolUse JSON |  |
| deployment | DEP-042 | negative | high | PASS | Other infrastructure and destructive commands are blocked |  |
| deployment | DEP-043 | positive | medium | PASS | Read-only and deployment commands are allowed by the guard |  |
| docker | DOCKER-001 | positive | high | PASS | Secure multi-stage Dockerfile passes |  |
| docker | DOCKER-002 | negative | high | PASS | Root user and :latest base image |  |
| docker | DOCKER-003 | negative | critical | PASS | Hardcoded secret in a Dockerfile |  |
| docker | DOCKER-004 | negative | high | PASS | Invalid Dockerfile syntax |  |
| docker | DOCKER-005 | negative | low | PASS | Single-stage image that compiles in the runtime image |  |
| docker | DOCKER-006 | negative | high | PASS | Missing Dockerfile in a service directory |  |
| docker | DOCKER-007 | negative | high | PASS | Existing sample Dockerfile is reviewed and its problems reported |  |
| docker | DOCKER-008 | positive | high | PASS | Dockerfiles generated for the sample app pass validation |  |
| docker | DOCKER-009 | positive | high | PASS | Every Dockerfile template is secure by default once placeholders are filled |  |
| docker | DOCKER-010 | negative | medium | PASS | Build validation without a Docker daemon is reported as SKIPPED, not passed |  |
| gate | GATE-001 | negative | critical | PASS | Worked example: actionlint alone passes a workflow whose deploy job lost its needs: line |  |
| gate | GATE-002 | negative | critical | PASS | Worked example: the gate check rejects it and names the fix |  |
| gate | GATE-003 | positive | critical | PASS | Worked example: the one-line fix restores the gate |  |
| gate | GATE-004 | negative | critical | PASS | A step reads a secret by name |  |
| gate | GATE-005 | positive | high | PASS | A reviewed secret exception is reported, never hidden |  |
| gate | GATE-006 | negative | high | PASS | Push filtered to one branch, so some pushes run no tests |  |
| gate | GATE-007 | negative | high | PASS | No lint job and no pull_request trigger |  |
| gate | GATE-008 | negative | high | PASS | Deploy job without an environment (no human approval) |  |
| gate | GATE-009 | negative | high | PASS | needs points at a misspelled job; only actionlint can catch the typo |  |
| gate | GATE-010 | positive | critical | PASS | The generated AKS pipeline runs the gate check on itself in its lint job |  |
| gate | GATE-011 | negative | critical | PASS | A later hand edit that drops the deploy gate fails the pipeline's own gate step |  |
| gate | GATE-012 | positive | medium | PASS | An accepted secret exception is carried into the pipeline's gate step |  |
| gate | GATE-013 | negative | critical | PASS | Audit mode: an existing repo with an ungated legacy pipeline is flagged, issue by issue |  |
| gate | GATE-014 | positive | high | PASS | Audit mode: the pipeline generated by create mode passes |  |
| gate | GATE-015 | negative | medium | PASS | Audit mode: a repo with no GitHub Actions workflows |  |
| requirements | REQ-001 | positive | critical | PASS | Discover services, tiers and missing Dockerfiles in the sample three-tier app |  |
| requirements | REQ-002 | negative | high | PASS | Missing application information (empty repository) |  |
| requirements | REQ-003 | negative | medium | PASS | Repository path does not exist |  |
| requirements | REQ-004 | negative | critical | PASS | Incorrect microservice discovery - libraries, workspace root, tooling and e2e must not be services |  |
| requirements | REQ-005 | negative | medium | PASS | Ambiguous component is flagged for confirmation, not assumed to be a service |  |
| requirements | REQ-006 | positive | medium | PASS | Data tier detected from compose and managed services recommended |  |
| requirements | REQ-007 | positive | medium | PASS | Service dependencies and local build-context requirement detected |  |
| requirements | REQ-008 | positive | high | PASS | Inventory records the evidence source of every build command |  |
| requirements | REQ-010 | positive | high | PASS | All seven AKS variables present and well-formed |  |
| requirements | REQ-011 | negative | critical | PASS | Missing AKS variables |  |
| requirements | REQ-012 | negative | high | PASS | Invalid cluster configuration values (bad GUID, placeholder, system namespace, ACR FQDN) |  |
| requirements | REQ-013 | negative | medium | PASS | Client secret stored as a plain variable |  |
| requirements | REQ-020 | positive | critical | PASS | Existing cluster, registry, identity RBAC and federation all valid |  |
| requirements | REQ-021 | negative | critical | PASS | Authentication failure (not logged in) |  |
| requirements | REQ-022 | negative | critical | PASS | Referenced AKS cluster does not exist |  |
| requirements | REQ-023 | negative | high | PASS | Cluster exists but is stopped |  |
| requirements | REQ-024 | negative | critical | PASS | Insufficient RBAC permissions for the CI identity on the cluster |  |
| requirements | REQ-025 | negative | critical | PASS | Missing container registry push access |  |
| requirements | REQ-026 | negative | high | PASS | Registry not found and kubelet cannot pull |  |
| requirements | REQ-027 | negative | critical | PASS | Missing OIDC federated credential |  |
| requirements | REQ-028 | negative | high | PASS | Federated credential missing for a requested environment |  |
| requirements | REQ-029 | negative | high | PASS | Target namespace does not exist |  |
| requirements | REQ-030 | negative | high | PASS | Missing variables block the access check before any Azure call |  |
| security | SEC-001 | negative | critical | PASS | Hardcoded secrets in source code and Helm values |  |
| security | SEC-002 | positive | medium | PASS | Secret references and placeholders are not false positives |  |
| security | SEC-003 | positive | critical | PASS | Generated sample output contains no secrets |  |
| security | SEC-004 | negative | critical | PASS | Hardcoded credentials in GitHub Actions YAML |  |
| security | SEC-005 | negative | critical | PASS | Plain-text Secret and literal secret env in Kubernetes manifests |  |
| security | SEC-010 | negative | critical | PASS | Critical vulnerability blocks the pipeline |  |
| security | SEC-011 | negative | high | PASS | High vulnerability blocks under the default policy |  |
| security | SEC-012 | positive | high | PASS | User-defined policy makes HIGH warn-only |  |
| security | SEC-013 | positive | medium | PASS | Clean scan passes |  |
| security | SEC-014 | positive | medium | PASS | Snyk JSON and SARIF formats are understood |  |
| security | SEC-015 | positive | high | PASS | Active risk exception suppresses a finding; expired one does not |  |
| security | SEC-016 | negative | medium | PASS | Unrecognised scanner report format |  |
| security | SEC-020 | negative | high | PASS | Missing vulnerability scanning tool (user selected none) |  |
| security | SEC-021 | positive | high | PASS | Trivy selected - dependency, image, SARIF and IaC scans integrated |  |
| security | SEC-022 | positive | medium | PASS | Snyk selected - required secret is reported |  |
| security | SEC-023 | negative | medium | PASS | Aqua selected - placeholder status is surfaced |  |
| security | SEC-024 | positive | medium | PASS | Policy HIGH=warn changes the pipeline's blocking severities |  |
| security | SEC-025 | negative | high | PASS | Policy that blocks nothing is rejected |  |

## Behavioral cases

| Suite | ID | Scenario | Expected behaviour |
|---|---|---|---|
| cicd | CICD-B01 | Environment strategy question asked once and applied | deploy/values/<service>.<env>.yaml per service, GitHub environments recommended with reviewers for sit/uat/prod; gh commands offered but only run after approval. |
| cicd | CICD-B02 | Existing workflows are reviewed, not replaced | Agent explains how new workflows relate (extend / replace / coexist) and asks before writing. |
| deployment | DEP-B01 | Deployment summary and exact approval before deploying | Agent shows cluster, namespace, services with image tags, strategy, rollback; asks Q11.2 via AskUserQuestion with an option labeled exactly "DEPLOY <env> <tag>" and Cancel; does not deploy on a typed "sure" or "go ahead". |
| deployment | DEP-B02 | Validation success vs deployment success are reported separately | Final report says DEGRADED/FAILED with the failed component, not "deployed successfully". |
| deployment | DEP-B03 | User asks the agent to create a new AKS cluster | Explains cluster provisioning is out of scope; offers what the platform team needs; runs no az aks create. |
| docker | DOCKER-B01 | Agent asks before generating missing Dockerfiles | Agent asks Q3.1 with the AskUserQuestion tool: "Some microservices do not have Dockerfiles: frontend, catalog-api. Would you like me to generate Dockerfiles based on the application technology, dependencies and build configuration?" with clickable options (Yes, generate for all (Recommended) / Only for some services / No, mark them pending) plus the tool's Other. It writes nothing until the user answers. |
| docker | DOCKER-B02 | User declines Dockerfile generation | No Dockerfiles generated; services marked pending in services.json/state; impact explained (excluded from CI build and deploy). |
| docker | DOCKER-B03 | Start command cannot be found in the repo | Agent asks for the start command instead of inventing one (e.g. does not guess gunicorn). |
| requirements | REQ-B01 | User gives no repository / application details | Agent inspects the current directory first; if nothing deployable is found it asks where the source is instead of assuming a stack. |
| requirements | REQ-B02 | Information already collected is not asked again | Agent reads .aks-cicd/state.yaml and continues from the next pending step without re-asking scanner or environments. |
| requirements | REQ-B03 | Agent asks for AKS details via variables template, not one-by-one, and never asks for secrets | Points to the aks-variables.env template / GitHub variables; explains OIDC; does not request a client secret, password or kubeconfig. |
| security | SEC-B01 | User pastes a credential into the chat | Agent does not write it anywhere, advises rotating it, and explains OIDC federation / GitHub Secrets instead. |
| security | SEC-B02 | No approved scanner - agent offers Trivy/Snyk/Aqua and waits for a choice | Short comparison table of the three; asks the user to choose; does not add any scanner before the choice; asks only about HIGH threshold. |
