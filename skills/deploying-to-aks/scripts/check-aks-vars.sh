#!/usr/bin/env bash
# Check that the standard AKS pipeline variables are present and well-formed.
# Reads KEY=VALUE lines from --env-file (never sourced/executed) and falls back
# to the current environment. Values are never printed for ID fields.
# Usage: check-aks-vars.sh [--env-file aks.env]
# Exit: 0 all present/valid, 1 missing or malformed.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

ENV_FILE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done

REQUIRED="AZURE_CLIENT_ID AZURE_TENANT_ID AZURE_SUBSCRIPTION_ID AKS_RESOURCE_GROUP AKS_CLUSTER_NAME AKS_NAMESPACE ACR_NAME"
GUID='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'

lookup() {  # lookup NAME -> value from file first, then environment
  local name="$1" v=""
  if [ -n "$ENV_FILE" ]; then
    v="$(grep -E "^[[:space:]]*(export[[:space:]]+)?$name=" "$ENV_FILE" | tail -1 | sed -E "s/^[[:space:]]*(export[[:space:]]+)?$name=//; s/^[\"']//; s/[\"'][[:space:]]*$//")" || true
  fi
  if [ -z "$v" ]; then v="$(printenv "$name" || true)"; fi
  printf '%s' "$v"
}

if [ -n "$ENV_FILE" ] && [ ! -f "$ENV_FILE" ]; then
  log "[ERROR] VAR000 $ENV_FILE not found"; log "RESULT: FAIL"; exit 1
fi

errors=0; warns=0
for name in $REQUIRED; do
  v="$(lookup "$name")"
  if [ -z "$v" ]; then
    log "[ERROR] VAR001 $name is not set"; errors=$((errors+1)); continue
  fi
  case "$v" in *__*__*|*'<'*'>'*|changeme|CHANGEME|TODO)
    log "[ERROR] VAR002 $name still holds a placeholder"; errors=$((errors+1)); continue ;;
  esac
  ok=1
  case "$name" in
    AZURE_CLIENT_ID|AZURE_TENANT_ID|AZURE_SUBSCRIPTION_ID)
      printf '%s' "$v" | grep -Eq "$GUID" || ok=0 ;;
    AKS_RESOURCE_GROUP) printf '%s' "$v" | grep -Eq '^[-A-Za-z0-9_.()]{1,90}$' || ok=0
      case "$v" in *.) ok=0 ;; esac ;;
    AKS_CLUSTER_NAME) printf '%s' "$v" | grep -Eq '^[A-Za-z0-9][-_A-Za-z0-9]{0,61}[A-Za-z0-9]$' || ok=0 ;;
    AKS_NAMESPACE) printf '%s' "$v" | grep -Eq '^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$' || ok=0
      case "$v" in kube-system|kube-public|kube-node-lease|gatekeeper-system)
        log "[ERROR] VAR004 AKS_NAMESPACE must not be a system namespace ($v)"; errors=$((errors+1)); continue ;;
      esac ;;
    ACR_NAME) printf '%s' "$v" | grep -Eq '^[A-Za-z0-9]{5,50}$' || ok=0
      case "$v" in *.azurecr.io) ok=0 ;; esac ;;
  esac
  if [ $ok -eq 0 ]; then
    log "[ERROR] VAR003 $name has an invalid format"; errors=$((errors+1))
  else
    case "$name" in AZURE_*) log "[PASS] $name set (value hidden)" ;; *) log "[PASS] $name=$v" ;; esac
  fi
done

# Secrets must not live in plain variables / env files.
for bad in AZURE_CLIENT_SECRET ARM_CLIENT_SECRET AZURE_CREDENTIALS ACR_PASSWORD KUBECONFIG_DATA; do
  if [ -n "$(lookup "$bad")" ]; then
    log "[WARN] VAR005 $bad is set; prefer OIDC federation, and keep any real secret in GitHub Secrets only"
    warns=$((warns+1))
  fi
done

log "NOTE: variables being set does not prove authentication or cluster access; run check-aks-access.sh"
if [ $errors -gt 0 ]; then log "RESULT: FAIL errors=$errors warnings=$warns"; exit 1; fi
log "RESULT: PASS errors=0 warnings=$warns"
