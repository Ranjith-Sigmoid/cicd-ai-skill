#!/usr/bin/env bash
# Step 11: gated Helm rolling deployment to the EXISTING AKS cluster.
#
# Refuses to run unless ALL of these hold:
#   1. .aks-cicd/validation-<env>.json exists, status READY, < 24h old,
#      and was produced for the current git commit
#   2. --confirm exactly equals "DEPLOY <env> <image-tag>" (typed by the user
#      after seeing the deployment summary)
#   3. kube context targets AKS_CLUSTER_NAME and AKS_NAMESPACE already exists
#   4. env is not prod (prod goes through the GitHub environment approval gate)
#      unless --allow-local-prod
#
# Usage: deploy.sh --repo <dir> --env <env> --image-tag <tag> --confirm "DEPLOY <env> <tag>"
#                  [--service <name>]... [--chart path] [--values-root path]
#                  [--env-file aks.env] [--timeout 10m] [--auto-rollback] [--dry-run]
# Exit: 0 deployed, 3 refused by a gate, 5 deployment failed.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

REPO=""; ENVN=""; TAG=""; CONFIRM=""; CHART=""; VROOT=""; ENV_FILE=""; TIMEOUT="10m"
AUTO_RB=0; DRY=0; LOCAL_PROD=0; MAX_AGE_H=24; SERVICES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) REPO="$2"; shift 2 ;;
    --env) ENVN="$2"; shift 2 ;;
    --image-tag) TAG="$2"; shift 2 ;;
    --confirm) CONFIRM="$2"; shift 2 ;;
    --service) SERVICES+=("$2"); shift 2 ;;
    --chart) CHART="$2"; shift 2 ;;
    --values-root) VROOT="$2"; shift 2 ;;
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --auto-rollback) AUTO_RB=1; shift ;;
    --dry-run) DRY=1; shift ;;
    --allow-local-prod) LOCAL_PROD=1; shift ;;
    --max-report-age-hours) MAX_AGE_H="$2"; shift 2 ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done
refuse() { log "DEPLOYMENT REFUSED: $*"; exit 3; }
[ -n "$REPO" ] && [ -n "$ENVN" ] && [ -n "$TAG" ] || refuse "--repo, --env and --image-tag are required"
REPO="$(cd "$REPO" && pwd)"
CHART="${CHART:-$REPO/deploy/chart}"
VROOT="${VROOT:-$REPO/deploy/values}"

if [ -n "$ENV_FILE" ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|\#*) continue ;; esac
    line="${line#export }"; key="${line%%=*}"; val="${line#*=}"; val="${val%\"}"; val="${val#\"}"
    case "$key" in AKS_*|ACR_NAME|AZURE_SUBSCRIPTION_ID) export "$key=$val" ;; esac
  done < "$ENV_FILE"
fi

# Gate 1: validation report -------------------------------------------------
REPORT="$REPO/.aks-cicd/validation-$ENVN.json"
[ -f "$REPORT" ] || refuse "no validation report for '$ENVN'. Run predeploy-validate.sh first."
"$PY" - "$REPORT" "$MAX_AGE_H" "$REPO" "$ENVN" "$SKILL_LIB" <<'PYEOF' || exit 3
import datetime, json, subprocess, sys
sys.path.insert(0, sys.argv[5])
from worktree import fingerprint
r = json.load(open(sys.argv[1])); max_h = float(sys.argv[2]); repo = sys.argv[3]; env = sys.argv[4]
def no(msg):
    print("DEPLOYMENT REFUSED: " + msg); sys.exit(3)
if r.get("environment") != env:
    no("validation report is for '%s', not '%s'" % (r.get("environment"), env))
if r.get("status") != "READY":
    no("validation status is %s (blocking: %s). Fix and re-run predeploy-validate.sh."
       % (r.get("status"), ", ".join(r.get("blocking", [])) or "?"))
age = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(r["generated_at"])
if age.total_seconds() > max_h * 3600:
    no("validation report is %.1fh old (max %sh); re-validate" % (age.total_seconds() / 3600, max_h))
head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if r.get("git_sha") and head and r["git_sha"] != head:
    no("repository changed since validation (%s -> %s); re-validate" % (r["git_sha"][:8], head[:8]))
if r.get("worktree") and r["worktree"] != fingerprint(repo):
    no("files changed since validation (uncommitted or untracked changes); re-validate")
print("[PASS] validation report READY (%s)" % r["generated_at"])
PYEOF

# Gate 2: explicit approval ---------------------------------------------------
EXPECTED="DEPLOY $ENVN $TAG"
if [ "$CONFIRM" != "$EXPECTED" ]; then
  refuse "explicit user approval missing. Show the deployment summary, then ask the user to type: $EXPECTED"
fi
log "[PASS] explicit approval received"

# Gate 4: prod policy -----------------------------------------------------------
if [ "$ENVN" = prod ] && [ $LOCAL_PROD -eq 0 ]; then
  refuse "prod deploys run through the GitHub 'prod' environment (required reviewers). Use the CD workflow."
fi

# Gate 3: target cluster / namespace -----------------------------------------
: "${AKS_CLUSTER_NAME:?AKS_CLUSTER_NAME not set}" "${AKS_NAMESPACE:?AKS_NAMESPACE not set}" "${ACR_NAME:?ACR_NAME not set}"
have helm && have kubectl || refuse "helm and kubectl are required"
ctx="$(kubectl config current-context 2>/dev/null || true)"
case "$ctx" in *"$AKS_CLUSTER_NAME"*) log "[PASS] kube context $ctx" ;;
  *) refuse "kube context '${ctx:-none}' is not $AKS_CLUSTER_NAME (az aks get-credentials ... first)" ;; esac
kubectl get namespace "$AKS_NAMESPACE" -o name >/dev/null 2>&1 \
  || refuse "namespace $AKS_NAMESPACE does not exist; creating it needs separate explicit approval"
log "[PASS] namespace $AKS_NAMESPACE exists"

if [ ${#SERVICES[@]} -eq 0 ]; then
  for svc in $(list_services "$VROOT"); do SERVICES+=("$svc"); done
fi
[ ${#SERVICES[@]} -gt 0 ] || refuse "no services found under $VROOT"

# Deploy ------------------------------------------------------------------------
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RECORD="$REPO/.aks-cicd/logs/deploy-$ENVN-$STAMP.tsv"
mkdir -p "$(dirname "$RECORD")"
printf 'service\tprevious_revision\tresult\n' > "$RECORD"
failed=0
for svc in "${SERVICES[@]}"; do
  base="$VROOT/$svc.yaml"; envf="$VROOT/$svc.$ENVN.yaml"
  [ -f "$envf" ] || { log "[ERROR] $svc: missing $envf"; failed=1; continue; }
  prev="$(helm history "$svc" -n "$AKS_NAMESPACE" --max 1 -o json 2>/dev/null | "$PY" -c 'import json,sys
try: print(json.load(sys.stdin)[-1]["revision"])
except Exception: print("none")' || echo none)"
  args=(upgrade --install "$svc" "$CHART" -n "$AKS_NAMESPACE")
  [ -f "$base" ] && args+=(-f "$base")
  args+=(-f "$envf" --set "image.registry=$ACR_NAME.azurecr.io" --set "image.tag=$TAG" --wait --timeout "$TIMEOUT")
  [ $AUTO_RB -eq 1 ] && args+=(--atomic)
  [ $DRY -eq 1 ] && args+=(--dry-run)
  log "--- helm ${args[*]}"
  if helm "${args[@]}"; then
    printf '%s\t%s\t%s\n' "$svc" "$prev" "$([ $DRY -eq 1 ] && echo dry-run || echo deployed)" >> "$RECORD"
  else
    failed=1
    printf '%s\t%s\tfailed\n' "$svc" "$prev" >> "$RECORD"
    if [ "$prev" != none ]; then
      log "ROLLBACK: helm rollback $svc $prev -n $AKS_NAMESPACE --wait   (ask the user before running)"
    else
      log "ROLLBACK: first install failed; inspect with kubectl describe/logs. Removing it (helm uninstall $svc) needs user approval."
    fi
  fi
done
log "RECORD: $RECORD"
if [ $failed -ne 0 ]; then log "DEPLOYMENT RESULT: FAILED"; exit 5; fi
[ $DRY -eq 1 ] && log "DEPLOYMENT RESULT: DRY-RUN OK (nothing was changed)" \
  || log "DEPLOYMENT RESULT: APPLIED - run post-deploy-check.sh before declaring success"
