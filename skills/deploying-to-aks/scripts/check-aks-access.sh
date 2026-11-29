#!/usr/bin/env bash
# Read-only verification that the EXISTING AKS cluster, ACR and CI identity are
# usable. Never creates or changes anything.
#
# Usage: check-aks-access.sh [--env-file aks.env] [--repo org/name]
#                            [--environments "dev sit uat prod"]
#                            [--kube] [--image repo:tag]...
#   --kube   also check namespace/quota/permissions via the current kubectl context
#            (this tests the OPERATOR's kube permissions, not the CI identity's)
# Exit: 0 pass, 1 one or more mandatory checks failed.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

ENV_FILE=""; REPO="${GITHUB_REPOSITORY:-}"; ENVS=""; KUBE=0; IMAGES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --repo) REPO="$2"; shift 2 ;;
    --environments) ENVS="$2"; shift 2 ;;
    --kube) KUBE=1; shift ;;
    --image) IMAGES+=("$2"); shift 2 ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done

if [ -n "$ENV_FILE" ]; then
  [ -f "$ENV_FILE" ] || { err "env file not found: $ENV_FILE"; exit 64; }
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|\#*) continue ;; esac
    line="${line#export }"
    key="${line%%=*}"; val="${line#*=}"; val="${val%\"}"; val="${val#\"}"
    case "$key" in AZURE_CLIENT_ID|AZURE_TENANT_ID|AZURE_SUBSCRIPTION_ID|AKS_RESOURCE_GROUP|AKS_CLUSTER_NAME|AKS_NAMESPACE|ACR_NAME)
      export "$key=$val" ;;
    esac
  done < "$ENV_FILE"
fi

errors=0; warns=0
fail() { log "[ERROR] $1 $2"; errors=$((errors+1)); }
warn() { log "[WARN] $1 $2"; warns=$((warns+1)); }
pass() { log "[PASS] $1"; }
jget() { "$PY" -c 'import json,sys
d=json.load(sys.stdin)
for k in sys.argv[1].split("."):
    d = d.get(k) if isinstance(d, dict) else None
print("" if d is None else (json.dumps(d) if isinstance(d,(dict,list)) else d))' "$1"; }

for v in AZURE_CLIENT_ID AZURE_SUBSCRIPTION_ID AKS_RESOURCE_GROUP AKS_CLUSTER_NAME AKS_NAMESPACE ACR_NAME; do
  if [ -z "${!v:-}" ]; then fail VAR001 "$v is not set (run check-aks-vars.sh)"; fi
done
if [ $errors -gt 0 ]; then log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1; fi
SUB="$AZURE_SUBSCRIPTION_ID"

# 1. Authentication -----------------------------------------------------------
have az || { fail AUTH000 "Azure CLI not installed"; log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1; }
if ! az account show -o none 2>/dev/null; then
  fail AUTH001 "not authenticated to Azure (az login / azure/login OIDC). No further checks possible."
  log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1
fi
pass "Azure CLI authenticated"
if ! az account show --subscription "$SUB" -o none 2>/dev/null; then
  fail AUTH002 "current identity cannot access subscription (value hidden)"
  log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1
fi
pass "subscription accessible"

# 2. Cluster ------------------------------------------------------------------
if ! aks="$(az aks show --subscription "$SUB" -g "$AKS_RESOURCE_GROUP" -n "$AKS_CLUSTER_NAME" -o json 2>/dev/null)"; then
  fail CLU001 "AKS cluster $AKS_CLUSTER_NAME not found in $AKS_RESOURCE_GROUP (the skill never creates clusters; fix the variables)"
  log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1
fi
CLUSTER_ID="$(printf '%s' "$aks" | jget id)"
power="$(printf '%s' "$aks" | jget powerState.code)"
[ "$power" = "Running" ] && pass "cluster $AKS_CLUSTER_NAME exists and is Running (k8s $(printf '%s' "$aks" | jget kubernetesVersion))" \
  || fail CLU002 "cluster power state is '${power:-unknown}', not Running"
azure_rbac="$(printf '%s' "$aks" | jget aadProfile.enableAzureRbac)"
aad="$(printf '%s' "$aks" | jget aadProfile.managed)"
private="$(printf '%s' "$aks" | jget apiServerAccessProfile.enablePrivateCluster)"
wi="$(printf '%s' "$aks" | jget securityProfile.workloadIdentity.enabled)"
oidc="$(printf '%s' "$aks" | jget oidcIssuerProfile.enabled)"
[ "$private" = "True" ] || [ "$private" = "true" ] && \
  warn CLU003 "private cluster: GitHub-hosted runners cannot reach the API server; use self-hosted runners in the VNet or 'az aks command invoke'"
if [ "$wi" = "True" ] || [ "$wi" = "true" ]; then pass "workload identity enabled"; else
  warn CLU004 "workload identity not enabled; pod-to-Azure auth via workload identity unavailable until an admin enables it"; fi
[ "$oidc" = "True" ] || [ "$oidc" = "true" ] || warn CLU005 "OIDC issuer not enabled on cluster (needed for workload identity)"
[ "$aad" = "True" ] || [ "$aad" = "true" ] || warn CLU006 "Entra ID integration not enabled; cluster uses local accounts"

# 3. Registry -----------------------------------------------------------------
if acr="$(az acr show --subscription "$SUB" -n "$ACR_NAME" -o json 2>/dev/null)"; then
  ACR_ID="$(printf '%s' "$acr" | jget id)"; pass "ACR $ACR_NAME exists"
else
  ACR_ID=""; fail ACR001 "ACR $ACR_NAME not found or not visible to this identity"
fi
kubelet="$(printf '%s' "$aks" | jget identityProfile.kubeletidentity.objectId)"
if [ -n "$ACR_ID" ] && [ -n "$kubelet" ]; then
  pulls="$(az role assignment list --assignee "$kubelet" --scope "$ACR_ID" --include-inherited --query "[?roleDefinitionName=='AcrPull' || roleDefinitionName=='Owner' || roleDefinitionName=='Contributor'] | length(@)" -o tsv 2>/dev/null || echo "?")"
  case "$pulls" in
    "?") warn ACR003 "could not read kubelet AcrPull assignment (insufficient read permission?)" ;;
    0) fail ACR002 "AKS kubelet identity has no AcrPull on $ACR_NAME; pods will fail to pull images (an admin must run: az aks update --attach-acr)" ;;
    *) pass "AKS kubelet identity can pull from $ACR_NAME" ;;
  esac
fi

# 4. CI identity RBAC ---------------------------------------------------------
if roles="$(az role assignment list --assignee "$AZURE_CLIENT_ID" --all --include-inherited -o json 2>/dev/null)"; then
  check_role() {  # check_role "<role names |-sep>" <scope-prefix>
    printf '%s' "$roles" | "$PY" -c 'import json,sys
roles=set(sys.argv[1].split("|")); scope=sys.argv[2].lower()
ok=[r for r in json.load(sys.stdin) if r.get("roleDefinitionName") in roles and scope.startswith(r.get("scope","").lower().rstrip("/"))]
print("yes" if ok else "no")' "$1" "$2"
  }
  if [ -n "$ACR_ID" ]; then
    [ "$(check_role 'AcrPush|Owner|Contributor|Container Registry Repository Writer' "$ACR_ID")" = yes ] \
      && pass "CI identity can push to $ACR_NAME" \
      || fail RBAC001 "CI identity lacks AcrPush on $ACR_NAME"
  fi
  [ "$(check_role 'Azure Kubernetes Service Cluster User Role|Azure Kubernetes Service Cluster Admin Role|Contributor|Owner' "$CLUSTER_ID")" = yes ] \
    && pass "CI identity can fetch cluster credentials" \
    || fail RBAC002 "CI identity lacks 'Azure Kubernetes Service Cluster User Role' on the cluster"
  if [ "$azure_rbac" = "True" ] || [ "$azure_rbac" = "true" ]; then
    [ "$(check_role 'Azure Kubernetes Service RBAC Writer|Azure Kubernetes Service RBAC Admin|Azure Kubernetes Service RBAC Cluster Admin' "$CLUSTER_ID/namespaces/$AKS_NAMESPACE")" = yes ] \
      && pass "CI identity has Azure RBAC write access to namespace $AKS_NAMESPACE" \
      || fail RBAC003 "Azure RBAC enabled but CI identity has no 'AKS RBAC Writer' (or higher) on namespace $AKS_NAMESPACE"
  else
    warn RBAC004 "Kubernetes RBAC (not Azure RBAC): confirm a RoleBinding grants the CI identity edit rights in $AKS_NAMESPACE"
  fi
else
  warn RBAC000 "could not list role assignments for the CI identity (needs read permission); RBAC NOT verified"
fi

# 5. OIDC federation ----------------------------------------------------------
if fics="$(az ad app federated-credential list --id "$AZURE_CLIENT_ID" -o json 2>/dev/null)"; then
  gh="$(printf '%s' "$fics" | "$PY" -c 'import json,sys; print("\n".join(f.get("subject","") for f in json.load(sys.stdin) if "token.actions.githubusercontent.com" in f.get("issuer","")))')"
  if [ -z "$gh" ]; then
    fail AUTH003 "no GitHub OIDC federated credential on the CI app registration"
  else
    pass "GitHub OIDC federated credential(s) present"
    if [ -n "$REPO" ]; then
      printf '%s\n' "$gh" | grep -qx "repo:$REPO:ref:refs/heads/main" \
        && pass "federated subject for CI pushes from main" \
        || warn AUTH006 "missing federated subject repo:$REPO:ref:refs/heads/main (CI image push job will fail to log in)"
      for e in $ENVS; do
        printf '%s\n' "$gh" | grep -qx "repo:$REPO:environment:$e" \
          && pass "federated subject for environment '$e'" \
          || fail AUTH004 "missing federated subject repo:$REPO:environment:$e (wildcards are not supported)"
      done
    fi
  fi
else
  warn AUTH005 "could not read federated credentials (managed identity? check: az identity federated-credential list)"
fi

# 6. Image availability ---------------------------------------------------------
if [ -n "$ACR_ID" ]; then
  for IMAGE in ${IMAGES[@]+"${IMAGES[@]}"}; do
    az acr repository show -n "$ACR_NAME" --image "$IMAGE" -o none 2>/dev/null \
      && pass "image $IMAGE present in $ACR_NAME" || fail IMG001 "image $IMAGE not found in $ACR_NAME"
  done
fi

# 7. Namespace / quota (operator context) ----------------------------------------
if [ $KUBE -eq 1 ]; then
  if ! have kubectl; then fail NS000 "kubectl not installed"
  else
    ctx="$(kubectl config current-context 2>/dev/null || true)"
    case "$ctx" in *"$AKS_CLUSTER_NAME"*) pass "kube context '$ctx' targets $AKS_CLUSTER_NAME" ;;
      *) fail NS003 "kube context '${ctx:-none}' does not match $AKS_CLUSTER_NAME (az aks get-credentials first)" ;; esac
    if kubectl get namespace "$AKS_NAMESPACE" -o name >/dev/null 2>&1; then
      pass "namespace $AKS_NAMESPACE exists"
      for res in deployments services configmaps ingresses horizontalpodautoscalers poddisruptionbudgets; do
        [ "$(kubectl auth can-i create "$res" -n "$AKS_NAMESPACE" 2>/dev/null || true)" = yes ] \
          || fail RBAC005 "operator cannot create $res in $AKS_NAMESPACE"
      done
      q="$(kubectl get resourcequota -n "$AKS_NAMESPACE" -o name 2>/dev/null || true)"
      [ -n "$q" ] && log "[INFO] QUOTA resource quotas present: $(echo $q) - compare with chart requests x replicas" \
        || log "[INFO] QUOTA no ResourceQuota in $AKS_NAMESPACE"
    else
      fail NS001 "namespace $AKS_NAMESPACE does not exist (creating it needs explicit approval)"
    fi
  fi
fi

if [ $errors -gt 0 ]; then log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1; fi
log "RESULT: PASS errors=0 warnings=$warns"
