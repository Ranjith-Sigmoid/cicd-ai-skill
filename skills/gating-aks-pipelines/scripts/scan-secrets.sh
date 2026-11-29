#!/usr/bin/env bash
# Detect hardcoded secrets (built-in patterns + gitleaks when installed).
# Usage: scan-secrets.sh <path>...   Exit 1 if anything is found.
set -euo pipefail
. "$(dirname "$0")/_env.sh"
[ $# -gt 0 ] || { err "usage: scan-secrets.sh <path>..."; exit 64; }
rc=0
"$PY" "$SKILL_LIB/secretscan.py" "$@" || rc=1
if have gitleaks; then
  for p in "$@"; do
    log "--- gitleaks $p"
    gitleaks dir "$p" --no-banner --redact || rc=1
  done
else
  log "[INFO] gitleaks not installed; built-in patterns only"
fi
exit $rc
