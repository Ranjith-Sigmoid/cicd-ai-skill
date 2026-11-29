#!/usr/bin/env bash
# Run the validator test suites in assets/tests/test-*.yaml.
# Usage: run-validators.sh [--suite docker] [--id DOCKER-001] [--report file.md] [-v]
set -euo pipefail
. "$(dirname "$0")/_env.sh"
exec "$PY" "$SKILL_SCRIPTS/run_validators.py" "$@"
