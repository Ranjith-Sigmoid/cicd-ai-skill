#!/usr/bin/env bash
# Runs the acceptance tests with PyYAML/jsonschema (via scripts/run.sh fallback).
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/run.sh "$PWD/tests/test_acceptance.py" "$@"
