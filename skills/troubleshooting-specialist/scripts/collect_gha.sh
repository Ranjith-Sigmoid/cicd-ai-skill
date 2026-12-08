#!/usr/bin/env bash
# Read-only GitHub Actions evidence collector (gh run view only).
# Usage: collect_gha.sh <run-id> [--repo owner/name]
set -uo pipefail
run="${1:?run id required}"; repo=()
if [ "${2:-}" = "--repo" ] && [ -n "${3:-}" ]; then repo=(--repo "$3"); fi
command -v gh >/dev/null || { echo "BLOCKED: gh not installed"; exit 3; }
echo "\$ gh run view $run ${repo[*]}"
gh run view "$run" "${repo[@]}" 2>&1 | head -80
echo; echo "\$ gh run view $run --log-failed (last 300 lines)"
gh run view "$run" "${repo[@]}" --log-failed 2>&1 | tail -300
