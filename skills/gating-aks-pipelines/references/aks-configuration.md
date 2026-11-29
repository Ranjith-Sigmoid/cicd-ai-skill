# AKS configuration, identity and access

## Pipeline variables

| Variable | Example | Where | Notes |
|---|---|---|---|
| AZURE_CLIENT_ID | GUID | env var (or repo var if one identity) | App registration or user-assigned managed identity used by GitHub Actions |
| AZURE_TENANT_ID | GUID | repo variable | Entra tenant |
| AZURE_SUBSCRIPTION_ID | GUID | env variable | Subscription that holds the cluster |
| AKS_RESOURCE_GROUP | rg-shop-dev | env variable | |
| AKS_CLUSTER_NAME | aks-shop-dev | env variable | Must already exist |
| AKS_NAMESPACE | shop | env variable | Must already exist; never a system namespace |
| ACR_NAME | acrshop | repo variable | Name only, without `.azurecr.io` |

These are identifiers, not secrets. Use GitHub **variables** (`vars.*`) for them.
**Secrets** (`secrets.*`) are only for real credentials such as `SNYK_TOKEN` or
`SONAR_TOKEN`. With OIDC there is no Azure secret at all.

Set them (run only with the user's approval, since this changes the GitHub repo):

```bash
gh variable set AZURE_TENANT_ID --body "<tenant-guid>"
gh variable set ACR_NAME --body "acrshop"
gh api -X PUT repos/<org>/<repo>/environments/dev          # create environment
gh variable set AKS_NAMESPACE --env dev --body "shop"
gh variable set AKS_CLUSTER_NAME --env dev --body "aks-shop-dev"
# ...repeat per environment
```

## OIDC federation (Entra ID workload identity federation)

The platform team does this once per repo and environment. The skill never runs it:

```bash
APP_ID=<AZURE_CLIENT_ID>
az ad app federated-credential create --id "$APP_ID" --parameters '{
  "name": "github-<repo>-dev",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:<org>/<repo>:environment:dev",
  "audiences": ["api://AzureADTokenExchange"]
}'
```

- Jobs that use `environment: dev` present the subject `repo:<org>/<repo>:environment:dev`.
  The CI push job has no environment, so it presents `repo:<org>/<repo>:ref:refs/heads/main`
  and needs its own credential.
- Wildcard subjects aren't supported in standard federated credentials. Create one per
  environment and one for `ref:refs/heads/main`.
- For a user-assigned managed identity, use `az identity federated-credential create`
  instead.
- Workflows need `permissions: id-token: write` on the job that calls `azure/login`.

## Required Azure roles for the CI/CD identity

| Purpose | Role | Scope |
|---|---|---|
| Push images | AcrPush | the ACR |
| Get cluster credentials | Azure Kubernetes Service Cluster User Role | the AKS cluster |
| Deploy (Azure RBAC for Kubernetes enabled) | Azure Kubernetes Service RBAC Writer | `<cluster-id>/namespaces/<ns>` |
| Deploy (Kubernetes RBAC) | RoleBinding to `edit` ClusterRole for the identity's object ID | namespace |
| Verify images in CD | AcrPull (or AcrPush) | the ACR |

The cluster's kubelet identity needs **AcrPull** on the ACR (`az aks update --attach-acr`,
run by the platform team).

## Access-check failures and fixes

| Code | Meaning | Fix (platform team) |
|---|---|---|
| AUTH001 | Not logged in to Azure | `az login` locally; in CI check `azure/login` inputs and `id-token: write` |
| AUTH002 | Identity can't see the subscription | Check AZURE_SUBSCRIPTION_ID, or grant Reader |
| AUTH003/004 | No or missing federated credential subject | Create the credential above for each environment |
| CLU001 | Cluster not found | Fix AKS_RESOURCE_GROUP/AKS_CLUSTER_NAME. Never create a cluster. |
| CLU002 | Cluster stopped | Ask the cluster owner to start it |
| CLU003 | Private cluster | Use self-hosted runners in the VNet, or `az aks command invoke` |
| CLU004/005 | Workload identity or OIDC issuer off | `az aks update --enable-oidc-issuer --enable-workload-identity` (cluster owner) |
| ACR001 | Registry not found | Fix ACR_NAME |
| ACR002 | Kubelet can't pull | `az aks update --attach-acr <acr>` |
| RBAC001 | No AcrPush | `az role assignment create --role AcrPush --assignee <client-id> --scope <acr-id>` |
| RBAC002 | No Cluster User role | Assign the role on the cluster |
| RBAC003 | No namespace write (Azure RBAC) | Assign AKS RBAC Writer at the namespace scope |
| RBAC004 | Kubernetes RBAC in use | Create a RoleBinding for the identity's object ID |
| NS001 | Namespace missing | The namespace owner creates it (with quotas and labels) |
| IMG001 | Image tag not in ACR | Run CI for that commit (`build_all: true`) |

## Kubelogin

Entra-integrated clusters need kubelogin. `ci-cd.yml` uses `azure/use-kubelogin` and
`azure/aks-set-context` with `use-kubelogin: true`, so the pipeline authenticates as
the OIDC identity, not with admin credentials. Never use `--admin` credentials in pipelines.
