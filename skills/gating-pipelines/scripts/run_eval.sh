#!/usr/bin/env bash
# The evaluation: proves the validator rejects what it must and accepts what it should.
# Usage: scripts/run_eval.sh        Exit 0 only if every case behaves as expected.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$HERE")"; FX="$ROOT/assets/fixtures"
V="$HERE/validate.sh"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
pass=0; fail=0

expect() {  # expect <id> <description> <want-exit> <must-contain> -- <command...>
  local id="$1" desc="$2" want="$3" needle="$4"; shift 5
  local out rc
  out="$("$@" 2>&1)"; rc=$?
  if [ "$rc" = "$want" ] && { [ -z "$needle" ] || printf '%s' "$out" | grep -qF -- "$needle"; }; then
    printf '[PASS] %-8s %s\n' "$id" "$desc"; pass=$((pass+1))
  else
    printf '[FAIL] %-8s %s (exit %s, wanted %s; looked for: %s)\n' "$id" "$desc" "$rc" "$want" "$needle"
    printf '%s\n' "$out" | sed 's/^/           /' | tail -8; fail=$((fail+1))
  fi
}
AL_BIN="$(bash "$HERE/get_actionlint.sh")" || { echo "[FAIL] actionlint unavailable; the evaluation cannot run."; echo "EVAL: NOT RUN"; exit 2; }
export ACTIONLINT="$AL_BIN"
al() { "$AL_BIN" -no-color "$@"; }

echo "Worked example: the deploy job lost its needs: line"
expect WE-1 "actionlint alone passes the broken workflow" 0 "" -- al "$FX/worked-example/before.yml"
expect WE-2 "the gate check rejects it"                   1 "GATE-NEEDS jobs.deploy" -- "$V" "$FX/worked-example/before.yml"
expect WE-3 "the one-line fix passes both"                0 "VALIDATOR: PASS" -- "$V" "$FX/worked-example/after.yml"

echo "Each rule fails loudly"
expect R-1 "secret read by name"            1 "GATE-SECRETS"  -- "$V" "$FX/secret-by-name.yml"
expect R-2 "push filtered to one branch"    1 "GATE-PUSH"     -- "$V" "$FX/push-filtered.yml"
expect R-3 "no lint job, no PR trigger"     1 "GATE-PR-LINT"  -- "$V" "$FX/no-lint.yml"
expect R-4 "deploy without approval gate"   1 "GATE-APPROVAL" -- "$V" "$FX/no-approval.yml"
expect R-5 "actionlint catches a bad needs" 1 "actionlint rejected" -- "$V" "$FX/actionlint-error.yml"
expect R-6 "reviewed secret exception is reported, not hidden" 0 "[ALLOWED] GATE-SECRETS" -- "$V" --allow-secret DEPLOY_TOKEN "$FX/secret-by-name.yml"

echo "Generated workflow (scan -> render -> validate)"
cp -R "$FX/sample-repo" "$WORK/repo"
python3 "$HERE/scan_repo.py" "$WORK/repo" > "$WORK/spec.json"
expect G-1 "render the sample repo"           0 "WROTE" -- python3 "$HERE/render_workflow.py" --spec "$WORK/spec.json" --out "$WORK/repo/.github/workflows/ci.yml"
expect G-2 "generated workflow passes"        0 "VALIDATOR: PASS" -- "$V" "$WORK/repo/.github/workflows/ci.yml"
grep -v '^    needs: \[test\]$' "$WORK/repo/.github/workflows/ci.yml" > "$WORK/broken.yml"
expect G-3 "dropping its needs: is caught"    1 "GATE-NEEDS" -- "$V" "$WORK/broken.yml"
expect G-4 "existing file is not overwritten" 1 "REFUSED" -- python3 "$HERE/render_workflow.py" --spec "$WORK/spec.json" --out "$WORK/repo/.github/workflows/ci.yml"
python3 - "$WORK/spec.json" <<'PY'
import json, sys; s = json.load(open(sys.argv[1])); s["deploy"]["command"] = None; json.dump(s, open(sys.argv[1], "w"))
PY
expect G-5 "no deploy command: render asks"   1 "REFUSED: no deploy command" -- python3 "$HERE/render_workflow.py" --spec "$WORK/spec.json"

echo
echo "EVAL: $([ $fail -eq 0 ] && echo PASS || echo FAIL) ($pass passed, $fail failed)"
[ $fail -eq 0 ]
