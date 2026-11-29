#!/usr/bin/env bash
# One-time setup: create <skill-dir>/.venv with PyYAML. Safe to run repeatedly.
# Usage: setup.sh            (prints "READY: <python>" when done)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Prefer <skill-dir>/.venv; fall back to a user cache dir if the install dir is read-only.
if [ -w "$ROOT" ]; then VENV="$ROOT/.venv"
else VENV="${XDG_CACHE_HOME:-$HOME/.cache}/aks-cicd-skill/venv"; mkdir -p "$(dirname "$VENV")"; fi

if [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c 'import yaml' 2>/dev/null; then
  echo "READY: $VENV/bin/python"; exit 0
fi

PYBIN="${PYTHON:-}"
if [ -z "$PYBIN" ]; then
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 8))'; then
      PYBIN="$c"; break
    fi
  done
fi
[ -n "$PYBIN" ] || { echo "ERROR: Python 3.8+ not found. Install Python 3 and re-run." >&2; exit 1; }

# Reuse an interpreter that already has PyYAML (no venv needed).
if "$PYBIN" -c 'import yaml' 2>/dev/null; then
  echo "READY: $(command -v "$PYBIN") (PyYAML already installed)"; exit 0
fi

echo "Creating $VENV ..."
rm -rf "$VENV"
"$PYBIN" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r "$ROOT/scripts/requirements.txt"
"$VENV/bin/python" -c 'import yaml'
echo "READY: $VENV/bin/python"
