#!/usr/bin/env bash
# Read-only Kubernetes evidence collector. Only get/describe/logs/events/top.
# Usage: collect_k8s.sh <namespace> [label-selector|pod-name] [--context NAME]
set -uo pipefail
ns="${1:?namespace required}"; target="${2:-}"; ctx=()
if [ "${3:-}" = "--context" ] && [ -n "${4:-}" ]; then ctx=(--context "$4"); fi
command -v kubectl >/dev/null || { echo "BLOCKED: kubectl not installed"; exit 3; }
# --request-timeout keeps calls bounded without GNU timeout (not on macOS)
k() { echo; echo "\$ kubectl ${ctx[*]} $*"; kubectl "${ctx[@]}" --request-timeout=30s "$@" 2>&1 | head -200; }

k config current-context
k get pods -n "$ns" -o wide
k get events -n "$ns" --sort-by=.lastTimestamp
if [ -n "$target" ]; then
  if [[ "$target" == *=* ]]; then
    pods=$(kubectl "${ctx[@]}" --request-timeout=30s get pods -n "$ns" -l "$target" -o name 2>/dev/null | head -5)
  else
    pods="pod/$target"
  fi
  for p in $pods; do
    k describe -n "$ns" "$p"
    k logs -n "$ns" "$p" --all-containers --tail=100
    k logs -n "$ns" "$p" --all-containers --previous --tail=100
  done
fi
k get deploy,rs,svc,ingress,hpa,pdb -n "$ns"
k top pods -n "$ns"
