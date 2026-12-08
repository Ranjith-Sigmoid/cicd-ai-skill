# Skill selection rules

`plan_skills.py` applies these rules; this page explains them.

| Work | Internal specialist | External skills it may use (after consent) |
|---|---|---|
| Terraform | infrastructure-specialist | devops-skills:terraform-generator; cloud skill for the service |
| Bicep / ARM | infrastructure-specialist | azure:azure-prepare (azd projects), azure:azure-enterprise-infra-planner (networking) |
| CloudFormation / CDK | infrastructure-specialist | aws-core:aws-cloudformation, aws-core:aws-cdk |
| Dockerfile | docker-specialist | devops-skills:dockerfile-generator, devops-skills:dockerfile-validator |
| Kubernetes manifests | kubernetes-helm-specialist | devops-skills:k8s-yaml-generator/-validator; google-skills:gke-manifest-generation on GKE |
| Helm chart | kubernetes-helm-specialist | devops-skills:helm-generator/-validator |
| GitHub Actions | cicd-specialist | devops-skills:github-actions-generator/-validator |
| Azure Pipelines | cicd-specialist | devops-skills:azure-pipelines-generator/-validator |
| GitLab CI | cicd-specialist | devops-skills:gitlab-ci-generator |
| Validation | validation-specialist | none required (own scripts) |
| Troubleshooting | troubleshooting-specialist | opensre:investigate, devops-skills:k8s-debug, azure:azure-diagnostics, aws-core:aws-observability, google-skills:gke-workload-troubleshooting |

Cloud skills per service come from `knowledge/services.json` (`external_skills`).

Never:

- Kubernetes or Helm skills unless `kubernetes.enabled` or `helm.enabled` is true in the plan.
- AKS skills for Container Apps, App Service, Functions or VMs.
- `azure:azure-deploy`, `aws-core:aws-cdk` deploy, `google-skills:google-cicd-deploy` deploy steps, or any skill step that applies changes — those are permission F and happen only after `consent.py authorize`.
- A skill that is not in `knowledge/external-skills.json`.

If an external skill is declined or not installed, the internal specialist does the work itself with its own references and the plugin validators. Say which one was used.
