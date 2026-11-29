#!/usr/bin/env bash
# Step 10: run every pre-deployment validation and write a report.
# Deployment is allowed only when the report status is READY.
#
# Usage: predeploy-validate.sh --repo <dir> --env <dev|sit|uat|prod>
#          [--chart deploy/chart] [--values-root deploy/values]
#          [--env-file aks.env] [--image-tag <tag>] [--scan-report f.json]... [--policy p.yaml]
#          [--repo-slug org/name] [--offline] [--build]
#   --offline   skip Azure/cluster checks (they are recorded as NOT_RUN, so status is BLOCKED)
#
# Writes <repo>/.aks-cicd/validation-<env>.{json,md} (logs in .aks-cicd/logs/). Exit 0 READY, 1 BLOCKED.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

REPO=""; ENVN=""; CHART=""; VROOT=""; ENV_FILE=""; TAG=""; POLICY=""; SLUG=""; OFFLINE=0; BUILD=0
SCANS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) REPO="$2"; shift 2 ;;
    --env) ENVN="$2"; shift 2 ;;
    --chart) CHART="$2"; shift 2 ;;
    --values-root) VROOT="$2"; shift 2 ;;
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --image-tag) TAG="$2"; shift 2 ;;
    --scan-report) SCANS+=("$2"); shift 2 ;;
    --policy) POLICY="$2"; shift 2 ;;
    --repo-slug) SLUG="$2"; shift 2 ;;
    --offline) OFFLINE=1; shift ;;
    --build) BUILD=1; shift ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done
[ -n "$REPO" ] && [ -n "$ENVN" ] || { err "usage: predeploy-validate.sh --repo <dir> --env <env> ..."; exit 64; }
case "$ENVN" in dev|sit|uat|prod) ;; *) err "env must be dev|sit|uat|prod"; exit 64 ;; esac
REPO="$(cd "$REPO" && pwd)"
CHART="${CHART:-$REPO/deploy/chart}"
VROOT="${VROOT:-$REPO/deploy/values}"
OUT="$REPO/.aks-cicd"; LOGS="$OUT/logs"
mkdir -p "$LOGS"
RESULTS="$LOGS/$ENVN-results.tsv"; : > "$RESULTS"

run_check() {  # run_check <id> <mandatory:yes|no> <description> <cmd...>
  local id="$1" mand="$2" desc="$3"; shift 3
  local logf="$LOGS/$ENVN-$id.log" status
  if "$@" >"$logf" 2>&1; then status=PASS
  else status=FAIL; fi
  if [ "$status" = PASS ] && grep -q 'SKIPPED' "$logf"; then status=NOT_VERIFIED; fi
  if [ "$status" = PASS ] && grep -q '^\[WARN\]' "$logf"; then status=PASS_WITH_WARNINGS; fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$id" "$mand" "$status" "$desc" "$logf" >> "$RESULTS"
  printf '%-22s %-4s %-20s %s\n' "$id" "$mand" "$status" "$desc"
}
not_run() {  # not_run <id> <mandatory> <description> <reason>
  printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "NOT_RUN" "$3 ($4)" "-" >> "$RESULTS"
  printf '%-22s %-4s %-20s %s\n' "$1" "$2" "NOT_RUN" "$3 ($4)"
}

printf '%-22s %-4s %-20s %s\n' CHECK MAND STATUS DESCRIPTION

# Pipeline definitions
if [ -d "$REPO/.github/workflows" ]; then
  run_check workflows yes "GitHub Actions syntax/security" "$SKILL_SCRIPTS/validate-workflows.sh" "$REPO/.github/workflows"
else not_run workflows yes "GitHub Actions syntax/security" "no .github/workflows"; fi

# Dockerfiles
dfs=()
while IFS= read -r f; do dfs+=("$f"); done < <(find "$REPO" -name 'Dockerfile' -not -path '*/node_modules/*' -not -path '*/.git/*' -not -path '*/.aks-cicd/*' | sort)
if [ ${#dfs[@]} -gt 0 ]; then
  run_check dockerfiles yes "Dockerfile syntax/security (${#dfs[@]} files)" "$SKILL_SCRIPTS/validate-docker.sh" "${dfs[@]}"
  if [ $BUILD -eq 1 ]; then
    run_check docker-build no "Docker build feasibility" "$SKILL_SCRIPTS/validate-docker.sh" --build "${dfs[@]}"
  else not_run docker-build no "Docker build feasibility" "use --build, or rely on the CI build job"; fi
else not_run dockerfiles yes "Dockerfile syntax/security" "no Dockerfiles found"; fi

# Helm per service
if [ -f "$CHART/Chart.yaml" ] && [ -d "$VROOT" ]; then
  for svc in $(list_services "$VROOT"); do
    base="$VROOT/$svc.yaml"; envf="$VROOT/$svc.$ENVN.yaml"
    if [ ! -f "$envf" ]; then not_run "helm-$svc" yes "Helm render $svc/$ENVN" "missing $svc.$ENVN.yaml"; continue; fi
    args=("$CHART"); [ -f "$base" ] && args+=(-f "$base"); args+=(-f "$envf" --release "$svc")
    args+=(--set "image.tag=${TAG:-predeploy-validate}")
    run_check "helm-$svc" yes "Helm lint+render+policy $svc/$ENVN" "$SKILL_SCRIPTS/validate-helm.sh" "${args[@]}"
  done
elif [ -d "$REPO/deploy/k8s" ]; then
  run_check kubernetes yes "Kubernetes manifests" "$SKILL_SCRIPTS/validate-kubernetes.sh" "$REPO/deploy/k8s"
else not_run helm yes "Helm chart / manifests" "no chart at $CHART and no deploy/k8s"; fi

# Secrets
run_check secrets yes "Hardcoded secret scan" "$SKILL_SCRIPTS/scan-secrets.sh" "$REPO"

# Template placeholders left behind (e.g. __PORT__, __DEV_KEYVAULT_NAME__)
check_placeholders() {
  local targets=() hits
  for t in "$REPO/.github" "$REPO/deploy" ${dfs[@]+"${dfs[@]}"}; do [ -e "$t" ] && targets+=("$t"); done
  [ ${#targets[@]} -gt 0 ] || { echo "nothing to check"; return 0; }
  hits="$(grep -rEn '__[A-Z][A-Z0-9_]*__' "${targets[@]}" 2>/dev/null || true)"
  if [ -n "$hits" ]; then
    printf '%s\n' "$hits" | sed 's/^/[ERROR] TPL001 unresolved placeholder: /'; return 1
  fi
  echo "[PASS] no unresolved placeholders"
}
run_check placeholders yes "No unresolved template placeholders" check_placeholders

# AKS variables
vargs=(); [ -n "$ENV_FILE" ] && vargs=(--env-file "$ENV_FILE")
run_check aks-variables yes "AKS pipeline variables" "$SKILL_SCRIPTS/check-aks-vars.sh" ${vargs[@]+"${vargs[@]}"}

# Cluster, identity, registry, image availability
if [ $OFFLINE -eq 1 ]; then
  not_run aks-access yes "Cluster/auth/RBAC/ACR/namespace" "--offline"
else
  aargs=(${vargs[@]+"${vargs[@]}"} --kube --environments "$ENVN")
  [ -n "$SLUG" ] && aargs+=(--repo "$SLUG")
  if [ -n "$TAG" ]; then
    for svc in $(list_services "$VROOT"); do
      repo_name="$(grep -E '^[[:space:]]+repository:' "$VROOT/$svc.yaml" 2>/dev/null | head -1 | awk '{print $2}' | tr -d '"')"
      [ -n "$repo_name" ] && aargs+=(--image "$repo_name:$TAG")
    done
  fi
  run_check aks-access yes "Cluster/auth/RBAC/ACR/namespace" "$SKILL_SCRIPTS/check-aks-access.sh" "${aargs[@]}"
fi

# Image security: scanner reports, or images that exist in ACR (CI only pushes after its gate passes)
if [ ${#SCANS[@]} -gt 0 ]; then
  pargs=(); [ -n "$POLICY" ] && pargs=(--policy "$POLICY")
  run_check image-security yes "Vulnerability severity gate" "$SKILL_SCRIPTS/check-severity.sh" ${pargs[@]+"${pargs[@]}"} "${SCANS[@]}"
elif [ -n "$TAG" ] && [ $OFFLINE -eq 0 ]; then
  printf '%s\t%s\t%s\t%s\t%s\n' image-security yes INHERITED "Images tagged $TAG passed the CI scan gate before push (verify the CI run)" "-" >> "$RESULTS"
  printf '%-22s %-4s %-20s %s\n' image-security yes INHERITED "covered by CI gate (image must exist in ACR)"
else
  not_run image-security yes "Vulnerability severity gate" "no --scan-report and no --image-tag"
fi

"$PY" - "$RESULTS" "$OUT" "$ENVN" "$REPO" "$SKILL_LIB" <<'PYEOF'
import json, os, subprocess, sys, datetime
sys.path.insert(0, sys.argv[5])
from worktree import fingerprint
results, out, env, repo = sys.argv[1:5]
checks = []
for line in open(results):
    cid, mand, status, desc, logf = line.rstrip("\n").split("\t")
    checks.append({"id": cid, "mandatory": mand == "yes", "status": status, "description": desc, "log": logf})
ok = {"PASS", "PASS_WITH_WARNINGS", "INHERITED"}
blocking = [c for c in checks if c["mandatory"] and c["status"] not in ok]
try:
    sha = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
except OSError:
    sha = ""
report = {"environment": env, "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          "git_sha": sha or None, "worktree": fingerprint(repo) if sha else None, "status": "BLOCKED" if blocking else "READY",
          "blocking": [c["id"] for c in blocking], "checks": checks,
          "note": "READY means validations passed. It is not proof that a deployment will succeed."}
json.dump(report, open(os.path.join(out, "validation-%s.json" % env), "w"), indent=2)
md = ["# Pre-deployment validation: %s" % env, "", "Status: **%s**" % report["status"],
      "Generated: %s  Git: %s" % (report["generated_at"], sha or "n/a"), "",
      "| Check | Mandatory | Status | Description |", "|---|---|---|---|"]
md += ["| %s | %s | %s | %s |" % (c["id"], "yes" if c["mandatory"] else "no", c["status"], c["description"]) for c in checks]
if blocking:
    md += ["", "Blocking: " + ", ".join(report["blocking"]), "Deployment is blocked until these pass."]
md += ["", "_" + report["note"] + "_"]
open(os.path.join(out, "validation-%s.md" % env), "w").write("\n".join(md) + "\n")
print("\nSTATUS: %s%s" % (report["status"], (" (blocking: %s)" % ", ".join(report["blocking"])) if blocking else ""))
print("REPORT: %s" % os.path.join(out, "validation-%s.md" % env))
sys.exit(1 if blocking else 0)
PYEOF
