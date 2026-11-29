#!/usr/bin/env bash
# The validator: actionlint, then the gate check. Both must pass.
# Usage: scripts/validate.sh [--allow-secret NAME]... <workflow.yml>...
#        --allow-secret: a reviewed exception for one named secret (reported, never hidden)
# Exit:  0 pass, 1 a check failed, 2 a tool is missing (never skipped silently).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GATE_OPTS=(); FILES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --allow-secret) GATE_OPTS+=(--allow-secret "${2:-}"); shift 2 ;;
    *) FILES+=("$1"); shift ;;
  esac
done
[ ${#FILES[@]} -gt 0 ] || { echo "usage: validate.sh [--allow-secret NAME]... <workflow.yml>..."; exit 2; }

# actionlint is mandatory: use the installed one, or fetch the pinned release on first use.
# If it still can't be had, the validator did not run, and says so.
AL="$(bash "$HERE/get_actionlint.sh")" || AL=""
if [ -z "$AL" ]; then
  echo "[FAIL] actionlint unavailable and could not be fetched. Install it (brew install actionlint, or see"
  echo "       https://github.com/rhysd/actionlint/blob/main/docs/install.md) and re-run."
  echo "VALIDATOR: NOT RUN"
  exit 2
fi

# Python with PyYAML for the gate check (private venv on first run).
PY=python3
if ! "$PY" -c 'import yaml' 2>/dev/null; then
  VENV="$HERE/../.venv"
  # Installed copies (e.g. a plugin cache) may be read-only: use a user cache dir instead.
  if [ ! -x "$VENV/bin/python" ] && [ ! -w "$HERE/.." ]; then
    VENV="${XDG_CACHE_HOME:-$HOME/.cache}/gating-pipelines/venv"; mkdir -p "$(dirname "$VENV")"
  fi
  if [ ! -x "$VENV/bin/python" ]; then
    echo "First run: creating $VENV with PyYAML..." >&2
    python3 -m venv "$VENV" && "$VENV/bin/pip" install -q PyYAML >&2 || { echo "VALIDATOR: NOT RUN (PyYAML setup failed)"; exit 2; }
  fi
  PY="$VENV/bin/python"
fi

rc=0
echo "--- 1/2 actionlint"
if "$AL" -no-color "${FILES[@]}"; then
  echo "[PASS] actionlint"
else
  echo "[FAIL] actionlint rejected the workflow"
  rc=1
fi
echo "--- 2/2 gate check"
"$PY" "$HERE/check_gate.py" ${GATE_OPTS[@]+"${GATE_OPTS[@]}"} "${FILES[@]}" || rc=1

[ $rc -eq 0 ] && echo "VALIDATOR: PASS" || echo "VALIDATOR: FAIL"
exit $rc
