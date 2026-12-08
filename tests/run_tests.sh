#!/usr/bin/env bash
# Runs the acceptance tests with plain python3 (PyYAML is bundled).
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/run.sh "$PWD/tests/test_acceptance.py" "$@"
