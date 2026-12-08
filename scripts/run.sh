#!/usr/bin/env bash
# Runs a plugin Python script that needs PyYAML/jsonschema.
# Order: system python3 if both import; else `uv run` with pinned packages
# (uv caches them; no global install); else report BLOCKED.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$1"; shift
case "$script" in /*) ;; *) script="$here/$script" ;; esac
if python3 -c 'import yaml, jsonschema' >/dev/null 2>&1; then
  exec python3 "$script" "$@"
elif command -v uv >/dev/null 2>&1; then
  exec uv run --quiet --no-project --with 'pyyaml==6.0.2' --with 'jsonschema==4.23.0' python3 "$script" "$@"
else
  echo '{"status":"blocked","detail":"needs PyYAML and jsonschema (pip install pyyaml jsonschema) or uv"}'
  exit 3
fi
