#!/usr/bin/env bash
# Runs a plugin Python script with python3.
# PyYAML is bundled in lib/_vendor and validate_plan.py has a built-in schema
# check, so nothing needs installing or downloading. Installed PyYAML or
# jsonschema are used when present.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$1"; shift
case "$script" in /*) ;; *) script="$here/$script" ;; esac
if ! command -v python3 >/dev/null 2>&1; then
  echo '{"status":"blocked","detail":"python3 not found"}'
  exit 3
fi
exec python3 "$script" "$@"
