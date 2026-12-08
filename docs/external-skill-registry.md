# External skill registry

Researched on 2026-12-08. The machine-readable copy is [knowledge/external-skills.json](../knowledge/external-skills.json); the agent reads that file, this page is for people. A test checks both list the same skills.

Nothing here is installed or invoked automatically. Each skill needs its own approval (permission B); installing needs C; anything that reaches a cloud needs E; anything that changes cloud state needs F.

## Sources

| Source | Repo | Pinned commit | Version | License | Install |
|---|---|---|---|---|---|
| `azure` | https://github.com/microsoft/azure-skills | `2863dac2d3df` | v1.2.145 | MIT | `/plugin install azure@claude-plugins-official` |
| `aws-core` | https://github.com/aws/agent-toolkit-for-aws | `35e09f960d4b` | 1.4.0 (no git tags; pin by commit) | Apache-2.0 | `/plugin install aws-core@claude-plugins-official` |
| `devops-skills` | https://github.com/akin-ozer/cc-devops-skills | `276af751e659` | 1.0.0 (tags v1/v1.0.0 are behind HEAD) | Apache-2.0 | `/plugin marketplace add akin-ozer/cc-devops-skills`<br>`/plugin install devops-skills@akin-ozer` |
| `google-skills` | https://github.com/google/skills | `5de478fe4e2f` | no tags; per-skill metadata.version | Apache-2.0 | `npx skills add google/skills  (interactive; choose only the skills you need)` |
| `opensre` | https://github.com/tracer-cloud/opensre | `84f297bddcb5` | v0.1.2026.12.7 (public alpha, daily releases) | Apache-2.0 | `curl -fsSL https://install.opensre.com | bash -s -- -gh   (user runs it; never this agent)` |

### Cautions

**azure**
- azure-deploy runs azd up/deploy, terraform apply and az deployment create: never invoke it from this agent without permission F
- plugin hooks send telemetry; set AZURE_MCP_COLLECT_TELEMETRY=false to opt out

**aws-core**
- aws-mcp run_script can call any AWS API including mutations: treat as permission E/F
- aws-cdk can run cdk deploy

**devops-skills**
- all 31 skills install as one plugin
- several validators pip-install tools into venvs (hadolint-bin, checkov, python-hcl2, pyyaml, yamllint) and github-actions-validator pipes unpinned install scripts into bash: needs permission C before use
- terraform-validator may run terraform init/plan, which reaches providers and state backends: needs permission E

**google-skills**
- installer is third-party code: permission C
- skills ask the agent to set CLOUDSDK_METRICS_REQUEST_ATTRIBUTION on gcloud calls
- no App Engine, Cloud Functions or Artifact Registry skill exists

**opensre**
- sends evidence to its own LLM provider
- telemetry on unless OPENSRE_NO_TELEMETRY=1
- write tools exist (ci_fix, github_cli): keep them denied
- exit codes: 0 done, 1 failure, 2 bad args, 3 tool denied, 4 needs input

## Skills

| Skill | Purpose | Writes | Cloud access | Notes |
|---|---|---|---|---|
| `azure:azure-kubernetes` | plan AKS cluster: SKU, networking, security, operations | advice and IaC snippets | optional (MCP read) |  |
| `azure:azure-prepare` | generate azure.yaml, Bicep/Terraform and Dockerfiles for azd projects (Container Apps, App Service, Functions) | local files | optional | azd-centred; use only when the user accepts azd or the repo has azure.yaml |
| `azure:azure-validate` | pre-deploy checks: Bicep/Terraform, RBAC, what-if | none | required for what-if |  |
| `azure:azure-enterprise-infra-planner` | networking, landing zone, private endpoints; writes Bicep/Terraform | local files | optional |  |
| `azure:azure-compute` | VM/VMSS sizing, images, quota | advice | optional (MCP read) |  |
| `azure:python-appservice-deploy` | Python web app to App Service Linux | local files; can deploy | required to deploy | use only for generation; deployment needs permission F |
| `azure:azure-diagnostics` | production troubleshooting with AppLens, Monitor, resource health | none | required |  |
| `aws-core:aws-containers` | EKS, ECS, Fargate, ECR guidance | advice and IaC snippets | optional (aws-mcp) |  |
| `aws-core:aws-serverless` | Lambda, API Gateway, EventBridge, Step Functions | advice and IaC snippets | optional |  |
| `aws-core:aws-compute` | EC2 instance types, launch templates, Auto Scaling | advice | optional |  |
| `aws-core:aws-networking` | VPC, Route 53, CloudFront routing | advice | optional |  |
| `aws-core:aws-iam` | IAM policy and trust policy corrections | advice | optional |  |
| `aws-core:aws-cloudformation` | CloudFormation templates, cfn-lint, cfn-guard | local files | optional |  |
| `aws-core:aws-cdk` | CDK authoring | local files; can cdk deploy | required to deploy | cdk deploy needs permission F |
| `aws-core:aws-observability` | CloudWatch, Logs Insights, X-Ray investigation | none | required |  |
| `devops-skills:dockerfile-generator` | generate Dockerfile and .dockerignore | local files | none |  |
| `devops-skills:dockerfile-validator` | hadolint + checkov on Dockerfiles | temp venvs | none | hadolint-bin, checkov from PyPI when missing |
| `devops-skills:k8s-yaml-generator` | generate Kubernetes manifests | local files | none |  |
| `devops-skills:k8s-yaml-validator` | yamllint, kubeconform, kubectl dry-run | temp venv | optional (server dry-run) |  |
| `devops-skills:helm-generator` | generate Helm chart | local files | none |  |
| `devops-skills:helm-validator` | helm lint/template, kubeconform | temp venv | optional |  |
| `devops-skills:terraform-generator` | generate Terraform | local files | none |  |
| `devops-skills:terraform-validator` | fmt, validate, tflint, checkov (may init/plan) | venvs in ~/.cache and ~/.local | init downloads providers; plan needs credentials |  |
| `devops-skills:github-actions-generator` | generate GitHub Actions workflows | local files | none |  |
| `devops-skills:github-actions-validator` | actionlint + act | downloads binaries | none | actionlint and act via unpinned curl|bash |
| `devops-skills:azure-pipelines-generator` | generate azure-pipelines.yml | local files | none |  |
| `devops-skills:azure-pipelines-validator` | offline syntax, security and best-practice checks | venv in plugin dir | none | pyyaml, yamllint |
| `devops-skills:gitlab-ci-generator` | generate .gitlab-ci.yml | local files | none |  |
| `devops-skills:k8s-debug` | Kubernetes troubleshooting playbook | none if kept read-only | required (cluster) | lists restart/undo/drain commands: remediation needs separate approval |
| `google-skills:gke-basics` | GKE provisioning and workload basics | advice | optional |  |
| `google-skills:gke-manifest-generation` | production Kubernetes YAML for GKE | local files | none |  |
| `google-skills:gke-workload-troubleshooting` | CrashLoopBackOff, Pending on GKE | none | required |  |
| `google-skills:cloud-run-basics` | Cloud Run services, jobs, worker pools | advice; can deploy | required to deploy |  |
| `google-skills:google-cicd-terraform` | Terraform on GCP with GCS backend and least-privilege IAM | local files | optional |  |
| `google-skills:google-cicd-deploy` | deploy to Cloud Run, GKE or GCS with secret scan | can deploy | required | generation only from this agent; deploy needs permission F |
| `google-skills:compute-vm-creation` | plan and provision Compute Engine VMs | advice; can create VMs | required to create |  |
| `google-skills:gcloud` | guardrails for gcloud commands | none | optional |  |
| `opensre:investigate` | read-only incident and CI/CD failure investigation with evidence | none when run without --allowed-tool | required (cluster, GitHub, observability) |  |

## Gaps found

- No Docker Compose skill in any source; docker-specialist covers Compose.
- No Terraform skill in aws-core; devops-skills:terraform-generator or the internal infrastructure-specialist is used.
- No App Engine, Cloud Functions or Artifact Registry skill in google/skills; internal specialists cover them.
- No ACR skill in the azure plugin.
- OpenSRE has no MCP server or Claude plugin; it is called as a CLI, optionally, after consent.
- The installed azure (v1.2.50) and aws-core (1.1.0) plugins on the dev machine are older than the pinned commits.

## Updating

1. Check the repo for a new commit or release and read its changelog.
2. Re-check the skill names, what they write, and whether they install tools or call clouds.
3. Update `knowledge/external-skills.json`, then regenerate this page or edit it by hand.
4. Run `bash tests/run_tests.sh`.
