#!/usr/bin/env bash
# Step 1: build the application inventory (read-only).
# Usage: discover-microservices.sh [repo-dir] [--format json|md] [--out file.json]
# Exit: 0 inventory produced, 3 nothing deployable found (ask the user).
set -euo pipefail
. "$(dirname "$0")/_env.sh"
exec "$PY" "$SKILL_LIB/discover.py" "$@"
