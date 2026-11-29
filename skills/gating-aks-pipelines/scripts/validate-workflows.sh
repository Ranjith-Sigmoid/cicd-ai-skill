#!/usr/bin/env bash
# The workflow validator (Station D gate). All three must pass:
#   1. actionlint             valid GitHub Actions (mandatory; fetched if missing)
#   2. check_gate.py          tests on every push, lint on PRs, every deploy job needs the
#                             tests, deploy waits for an environment, no secret read by name
#   3. wflint.py              AKS rules: OIDC permissions, AKS variables, no infra commands
# The gate check runs on the CI/CD workflow: a file you pass, or ci-cd.yml in a directory.
#
# Usage: validate-workflows.sh [--require-aks-vars] [--allow-secret NAME]... <file|dir>...
# Exit:  0 pass, 1 a check failed, 2 actionlint unavailable (validator NOT RUN).
set -uo pipefail
. "$(dirname "$0")/_env.sh"

WF_OPTS=(); GATE_OPTS=(); TARGETS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --require-aks-vars) WF_OPTS+=("$1"); shift ;;
    --allow-secret) GATE_OPTS+=(--allow-secret "${2:-}"); shift 2 ;;
    *) TARGETS+=("$1"); shift ;;
  esac
done
[ ${#TARGETS[@]} -gt 0 ] || { err "usage: validate-workflows.sh [--require-aks-vars] [--allow-secret NAME]... <file|dir>..."; exit 64; }

FILES=(); GATE_FILES=()
for t in "${TARGETS[@]}"; do
  if [ -d "$t" ]; then
    for f in "$t"/*.yml "$t"/*.yaml; do [ -f "$f" ] && FILES+=("$f"); done
    [ -f "$t/ci-cd.yml" ] && GATE_FILES+=("$t/ci-cd.yml")
  else
    FILES+=("$t"); GATE_FILES+=("$t")
  fi
done
[ ${#FILES[@]} -gt 0 ] || { log "[ERROR] WF000 no workflow files in ${TARGETS[*]}"; log "VALIDATOR: FAIL"; exit 1; }

AL="$(bash "$SKILL_SCRIPTS/get_actionlint.sh")" || AL=""
if [ -z "$AL" ]; then
  log "[FAIL] actionlint unavailable and could not be fetched (brew install actionlint)."
  log "VALIDATOR: NOT RUN"; exit 2
fi

rc=0
log "--- 1/3 actionlint"
if "$AL" -no-color "${FILES[@]}"; then log "[PASS] actionlint"; else log "[FAIL] actionlint rejected the workflow"; rc=1; fi

log "--- 2/3 gate check"
if [ ${#GATE_FILES[@]} -gt 0 ]; then
  "$PY" "$SKILL_LIB/check_gate.py" ${GATE_OPTS[@]+"${GATE_OPTS[@]}"} "${GATE_FILES[@]}" || rc=1
else
  log "[FAIL] GATE-FILE no ci-cd.yml found to gate"; rc=1
fi

log "--- 3/3 AKS workflow rules"
"$PY" "$SKILL_LIB/wflint.py" "${FILES[@]}" || rc=1
# The seven AKS variables are required in the CI/CD workflow only (not e.g. codeql.yml).
if [ ${#WF_OPTS[@]} -gt 0 ] && [ ${#GATE_FILES[@]} -gt 0 ]; then
  "$PY" "$SKILL_LIB/wflint.py" --require-aks-vars "${GATE_FILES[@]}" | grep -E "WF009|RESULT" || true
  "$PY" "$SKILL_LIB/wflint.py" --require-aks-vars "${GATE_FILES[@]}" >/dev/null || rc=1
fi

[ $rc -eq 0 ] && log "VALIDATOR: PASS" || log "VALIDATOR: FAIL"
exit $rc
