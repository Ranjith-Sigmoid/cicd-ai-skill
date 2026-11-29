#!/usr/bin/env bash
# Test helper: copy a source tree into $WORK/repo as a fresh git repo and,
# optionally, write a validation report for it.
# Usage: make-repo.sh <source-dir> [report-status READY|BLOCKED] [env] [age-hours]
set -euo pipefail
src="$1"; status="${2:-}"; env="${3:-dev}"; age="${4:-0}"
rm -rf "$WORK/repo"; cp -R "$src" "$WORK/repo"; cd "$WORK/repo"
git init -q && git add -A && git commit -qm "initial" >/dev/null
if [ -n "$status" ]; then
  mkdir -p .aks-cicd
  "$PYTHON" - "$status" "$env" "$age" "$SKILL/scripts/lib" <<'PY'
import datetime, json, subprocess, sys
sys.path.insert(0, sys.argv[4])
from worktree import fingerprint
status, env, age = sys.argv[1], sys.argv[2], float(sys.argv[3])
ts = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=age)
sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
json.dump({"environment": env, "generated_at": ts.isoformat(timespec="seconds"), "git_sha": sha, "worktree": fingerprint("."),
           "status": status, "blocking": [] if status == "READY" else ["aks-access"], "checks": []},
          open(".aks-cicd/validation-%s.json" % env, "w"))
PY
fi
