#!/usr/bin/env bash
# Validate Dockerfiles: syntax + security rules, hadolint when installed,
# and an optional real build.
# Usage: validate-docker.sh [--build] [--json] <Dockerfile|dir>...
# Exit: 0 pass, 1 errors found, 2 build failed.
set -euo pipefail
. "$(dirname "$0")/_env.sh"

BUILD=0; ARGS=()
for a in "$@"; do
  case "$a" in
    --build) BUILD=1 ;;
    *) ARGS+=("$a") ;;
  esac
done
[ ${#ARGS[@]} -gt 0 ] || { err "usage: validate-docker.sh [--build] <Dockerfile|dir>..."; exit 64; }

rc=0
"$PY" "$SKILL_LIB/dockerlint.py" "${ARGS[@]}" || rc=1

if have hadolint; then
  log "--- hadolint"
  for p in "${ARGS[@]}"; do
    [ "$p" = "--json" ] && continue
    if [ -d "$p" ]; then
      find "$p" -name 'Dockerfile*' -not -path '*/node_modules/*' -print0 | xargs -0 -r hadolint --failure-threshold error || rc=1
    elif [ -f "$p" ]; then
      hadolint --failure-threshold error "$p" || rc=1
    fi
  done
else
  log "[INFO] hadolint not installed; built-in rules only"
fi

if [ "$BUILD" = 1 ]; then
  if ! have docker || ! docker info >/dev/null 2>&1; then
    log "BUILD: SKIPPED (docker daemon not reachable) - build feasibility NOT verified"
  else
    for p in "${ARGS[@]}"; do
      [ "$p" = "--json" ] && continue
      df="$p"; [ -d "$p" ] && df="$p/Dockerfile"
      [ -f "$df" ] || continue
      ctx="$(dirname "$df")"
      tag="aks-cicd-validate/$(basename "$ctx" | tr '[:upper:]' '[:lower:]'):local"
      log "--- docker build $ctx"
      if docker build -q -f "$df" -t "$tag" "$ctx" >/dev/null; then
        log "BUILD: PASS $df"
      else
        log "BUILD: FAIL $df"; rc=2
      fi
    done
  fi
fi
exit $rc
