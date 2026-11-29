# Sourced by the other scripts. Bash 3.2 compatible (macOS default).
SKILL_SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(dirname "$SKILL_SCRIPTS")"
SKILL_LIB="$SKILL_SCRIPTS/lib"
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
elif [ -x "$SKILL_ROOT/.venv/bin/python" ]; then
  PY="$SKILL_ROOT/.venv/bin/python"
elif [ -x "${XDG_CACHE_HOME:-$HOME/.cache}/aks-cicd-skill/venv/bin/python" ]; then
  PY="${XDG_CACHE_HOME:-$HOME/.cache}/aks-cicd-skill/venv/bin/python"
else
  PY="python3"
fi
# If the chosen interpreter has no PyYAML but the skill venv does (or can be made), use it.
if ! "$PY" -c 'import yaml' 2>/dev/null && [ -z "${PYTHON:-}" ]; then
  if [ -x "$SKILL_ROOT/.venv/bin/python" ]; then PY="$SKILL_ROOT/.venv/bin/python"
  else
    echo "First run: setting up the skill's Python environment (PyYAML)..." >&2
    _ready="$("$SKILL_SCRIPTS/setup.sh" 2>&2 | sed -n 's/^READY: \([^ ]*\).*/\1/p' | tail -1)"
    [ -n "$_ready" ] && [ -x "$_ready" ] && PY="$_ready"
  fi
fi
export PY SKILL_ROOT SKILL_SCRIPTS SKILL_LIB

# Services = deploy/values/<svc>.yaml (base files); env overrides are <svc>.<env>.yaml.
list_services() {
  local f n
  for f in "$1"/*.yaml; do
    [ -f "$f" ] || continue
    n="$(basename "$f" .yaml)"
    case "$n" in *.*) continue ;; esac
    printf '%s\n' "$n"
  done
}

have() { command -v "$1" >/dev/null 2>&1; }
log()  { printf '%s\n' "$*"; }
err()  { printf '%s\n' "$*" >&2; }
