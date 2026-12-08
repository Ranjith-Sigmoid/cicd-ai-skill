# Azure deployment workflow

| Service | Generate | Do not generate | External skills (with consent) |
|---|---|---|---|
| Container Apps | IaC (Terraform `azurerm_container_app_environment`, `azurerm_container_app`, ACR, Log Analytics, managed identity, role assignment AcrPull) or Bicep; Dockerfile if missing; scaling rules; pipeline | Helm, Kubernetes YAML | azure:azure-prepare (azd only), azure:azure-validate |
| App Service | IaC (plan, Linux web app, app settings, identity, slots); pipeline (zip/code deploy); Dockerfile only for custom container | Helm, Kubernetes YAML, Dockerfile by default | azure:azure-prepare, azure:python-appservice-deploy (generation only) |
| Functions | IaC (Flex Consumption or Premium plan, storage, app insights), `host.json`, trigger config, pipeline | Helm, Kubernetes YAML | azure:azure-prepare, azure:azure-validate |
| AKS | IaC (cluster, ACR, identity, network), Dockerfile, manifests or Helm, ingress, HPA, Key Vault CSI, pipeline | — | azure:azure-kubernetes, devops-skills:k8s-yaml-generator, devops-skills:helm-generator |
| VMs | IaC (VM/VMSS, NSG, Bastion), cloud-init, install script, reverse proxy, systemd unit, pipeline | Helm, Kubernetes YAML | azure:azure-compute |

Common: managed identity everywhere, Key Vault references for secrets, OIDC federated credentials for CI (no client secrets), Log Analytics workspace, tags from the client profile.

Validation extras (need E): `az deployment group what-if` for Bicep, `terraform plan` for Terraform. Both are read-only but reach the subscription.

Deployment (needs F, per environment): `terraform apply <saved plan>` or `az deployment group create`, run by the user or after `consent.py authorize`.
