#!/usr/bin/env bash
# Apply the vulnerability severity policy to scanner reports.
# Usage: check-severity.sh [--policy security-policy.yaml] <report.json|sarif>...
# Exit 1 when a finding hits a 'block' threshold.
set -euo pipefail
. "$(dirname "$0")/_env.sh"
exec "$PY" "$SKILL_LIB/gate.py" "$@"
