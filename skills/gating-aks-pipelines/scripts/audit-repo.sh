#!/usr/bin/env bash
# Audit mode: scan an EXISTING repo's CI/CD workflows for gating issues. Read-only.
#
# For every .github/workflows/*.yml it runs:
#   1. actionlint                        valid GitHub Actions (mandatory; fetched if missing)
#   2. check_gate.py --audit             gate rules by workflow type (see references/gate-rules.md)
#   3. wflint.py                         OIDC permissions, hardcoded secrets, infra-changing commands
# and prints one line per workflow plus every issue with its fix.
#
# Usage: audit-repo.sh <repo> [--allow-secret NAME]... [--report file.md]
# Exit:  0 no issues, 1 issues found, 2 actionlint unavailable, 3 no GitHub Actions workflows.
set -uo pipefail
. "$(dirname "$0")/_env.sh"

REPO=""; REPORT=""; GATE_OPTS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --allow-secret) GATE_OPTS+=(--allow-secret "${2:-}"); shift 2 ;;
    --report) REPORT="$2"; shift 2 ;;
    *) REPO="$1"; shift ;;
  esac
done
[ -n "$REPO" ] && [ -d "$REPO" ] || { err "usage: audit-repo.sh <repo> [--allow-secret NAME]... [--report file.md]"; exit 64; }

FILES=()
for f in "$REPO"/.github/workflows/*.yml "$REPO"/.github/workflows/*.yaml; do [ -f "$f" ] && FILES+=("$f"); done
if [ ${#FILES[@]} -eq 0 ]; then
  other=""
  for c in .gitlab-ci.yml azure-pipelines.yml Jenkinsfile .circleci/config.yml bitbucket-pipelines.yml; do
    [ -e "$REPO/$c" ] && other="$other $c"
  done
  log "No GitHub Actions workflows in $REPO/.github/workflows."
  [ -n "$other" ] && log "Other CI found:$other (not audited: this skill gates GitHub Actions)."
  log "Use create mode to generate a gated ci-cd.yml for this repo."
  log "AUDIT: NO WORKFLOWS"; exit 3
fi

AL="$(bash "$SKILL_SCRIPTS/get_actionlint.sh")" || AL=""
[ -n "$AL" ] || { log "[FAIL] actionlint unavailable and could not be fetched (brew install actionlint)."; log "AUDIT: NOT RUN"; exit 2; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
rc=0; total=0
ROWS=()
log "Auditing ${#FILES[@]} workflow(s) in $REPO"
for f in "${FILES[@]}"; do
  name="$(basename "$f")"
  "$AL" -no-color -oneline "$f" > "$TMP/al.txt" 2>&1; al_n=$(grep -c . "$TMP/al.txt" || true)
  "$PY" "$SKILL_LIB/check_gate.py" --audit ${GATE_OPTS[@]+"${GATE_OPTS[@]}"} "$f" > "$TMP/gate.txt" 2>&1
  gate_n=$(grep -c '^\[FAIL\]' "$TMP/gate.txt" || true)
  kind="$(sed -n 's/^   type: //p' "$TMP/gate.txt" | cut -d: -f1)"
  "$PY" "$SKILL_LIB/wflint.py" "$f" > "$TMP/wf.txt" 2>&1
  wf_n=$(grep -cE '^\[(ERROR|WARN)\]' "$TMP/wf.txt" || true)
  n=$((al_n + gate_n + wf_n)); total=$((total + n))
  [ $n -gt 0 ] && rc=1
  ROWS+=("| $name | ${kind:-?} | $al_n | $gate_n | $wf_n |")
  log ""
  log "=== $name  [$kind]  actionlint: $al_n  gate: $gate_n  AKS rules: $wf_n"
  sed 's/^/  [actionlint] /' "$TMP/al.txt"
  grep -E '^\[(FAIL|ALLOWED)\]' "$TMP/gate.txt" | sed 's/^/  /'
  grep -E '^\[(ERROR|WARN)\]' "$TMP/wf.txt" | sed 's/^/  /'
done

log ""
log "| Workflow | Type | actionlint | Gate | AKS rules |"
log "|---|---|---|---|---|"
printf '%s\n' "${ROWS[@]}"
log ""
if [ $rc -eq 0 ]; then log "AUDIT: PASS (no gating issues)"; else log "AUDIT: FAIL ($total issue(s)). Fix them, or run create mode to generate a gated ci-cd.yml."; fi

if [ -n "$REPORT" ]; then
  { echo "# Gating audit: $(basename "$(cd "$REPO" && pwd)")"; echo
    echo "| Workflow | Type | actionlint | Gate | AKS rules |"; echo "|---|---|---|---|---|"
    printf '%s\n' "${ROWS[@]}"; echo
    [ $rc -eq 0 ] && echo "Result: PASS" || echo "Result: FAIL ($total issues)"; } > "$REPORT"
  log "REPORT: $REPORT"
fi
exit $rc
