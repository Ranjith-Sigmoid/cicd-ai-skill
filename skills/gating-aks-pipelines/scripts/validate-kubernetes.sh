#!/usr/bin/env bash
# Validate Kubernetes manifests (files, dirs, or '-' for stdin).
# Built-in schema-lite + security rules; kubeconform for full schemas when installed.
# Usage: validate-kubernetes.sh [--allow-cluster-scoped] <file|dir|->...
set -euo pipefail
. "$(dirname "$0")/_env.sh"
[ $# -gt 0 ] || { err "usage: validate-kubernetes.sh <file|dir|->..."; exit 64; }

tmp=""
args=("$@")
# stdin can only be read once; buffer it so both tools see it.
for i in "${!args[@]}"; do
  if [ "${args[$i]}" = "-" ]; then
    tmp="$(mktemp -t k8s-validate.XXXXXX).yaml"; cat > "$tmp"; args[$i]="$tmp"
  fi
done
trap '[ -n "$tmp" ] && rm -f "$tmp"' EXIT

rc=0
"$PY" "$SKILL_LIB/k8slint.py" "${args[@]}" || rc=1
if have kubeconform; then
  log "--- kubeconform"
  files=()
  for a in "${args[@]}"; do case "$a" in --*) ;; *) files+=("$a") ;; esac; done
  kubeconform -strict -ignore-missing-schemas -summary \
    -schema-location default \
    -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
    "${files[@]}" || rc=1
else
  log "[INFO] kubeconform not installed; full OpenAPI schema validation skipped"
fi
exit $rc
