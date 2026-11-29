#!/usr/bin/env bash
# Lint and render a Helm chart for each values file, then validate the output.
# Usage: validate-helm.sh <chart-dir> [-f values.yaml]... [--set k=v]... [--release name]
# -f files are layered in order (same as helm). With no -f the chart defaults
# are rendered. Rendered output is passed through validate-kubernetes.sh. Exit 1 on any failure.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

CHART="${1:-}"; [ -n "$CHART" ] || { err "usage: validate-helm.sh <chart-dir> [-f values]..."; exit 64; }
shift
VALUES=(); SETS=(); RELEASE="validate"
while [ $# -gt 0 ]; do
  case "$1" in
    -f|--values) VALUES+=("$2"); shift 2 ;;
    --set) SETS+=(--set "$2"); shift 2 ;;
    --release) RELEASE="$2"; shift 2 ;;
    *) err "unknown arg $1"; exit 64 ;;
  esac
done
have helm || { log "[ERROR] HELM000 helm not installed"; log "RESULT: FAIL"; exit 1; }
[ -f "$CHART/Chart.yaml" ] || { log "[ERROR] HELM000 $CHART has no Chart.yaml"; log "RESULT: FAIL"; exit 1; }

if grep -q '^dependencies:' "$CHART/Chart.yaml"; then
  helm dependency build "$CHART" >/dev/null 2>&1 || log "[WARN] HELM003 could not build chart dependencies"
fi

lintlog="$(mktemp)"; trap 'rm -f "$lintlog"' EXIT
rc=0
fargs=()
for vf in ${VALUES[@]+"${VALUES[@]}"}; do
  [ -f "$vf" ] || { log "[ERROR] HELM000 values file not found: $vf"; log "HELM RESULT: FAIL"; exit 1; }
  fargs+=(-f "$vf")
done
label="${VALUES[*]:-<chart defaults>}"
log "=== $label"
if helm lint "$CHART" ${fargs[@]+"${fargs[@]}"} ${SETS[@]+"${SETS[@]}"} --strict >"$lintlog" 2>&1; then
  log "[PASS] helm lint"
else
  sed 's/^/    /' "$lintlog"; log "[ERROR] HELM001 helm lint failed for $label"; rc=1
fi
if out="$(helm template "$RELEASE" "$CHART" ${fargs[@]+"${fargs[@]}"} ${SETS[@]+"${SETS[@]}"} 2>&1)"; then
  log "[PASS] helm template"
  printf '%s\n' "$out" | "$SKILL_SCRIPTS/validate-kubernetes.sh" - || rc=1
else
  printf '%s\n' "$out" | sed 's/^/    /'; log "[ERROR] HELM002 helm template failed for $label"; rc=1
fi
[ $rc -eq 0 ] && log "HELM RESULT: PASS" || log "HELM RESULT: FAIL"
exit $rc
