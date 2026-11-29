#!/usr/bin/env bash
# Step 8: write ci.yml / cd.yml (+ codeql.yml, plan.py) into the application repo.
# Usage: render-workflows.sh --repo <dir> --scanner trivy|snyk|aqua|none|<snippet.yaml>
#          [--quality none|codeql|sonarqube|sonarcloud] [--policy security-policy.yaml]
#          [--services-json file] [--force]
# Existing files are never overwritten without --force.
set -euo pipefail
. "$(dirname "$0")/_env.sh"
exec "$PY" "$SKILL_LIB/render.py" "$@"
