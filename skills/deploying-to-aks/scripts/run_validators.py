#!/usr/bin/env python3
"""Validator test runner.

Loads assets/tests/test-*.yaml and runs every `type: automated` case:
  setup (optional shell) -> run (shell) -> compare with pass_criteria.
`type: behavioral` cases test the agent's conversation behaviour. They are listed
with their prompt and rubric for manual or agent-driven evaluation and are not
counted as pass/fail here.

Each case runs in a fresh temp dir ($WORK) with $SKILL (skill root), $FIX
(fixtures) and $SAMPLE (sample app) exported. `mocks: true` puts the mock
az/kubectl/helm first on PATH.

Usage: run.py [--suite docker] [--id DOCKER-001] [--report results.md] [-v]
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
TESTS = os.path.join(SKILL, "assets", "tests")
FIXTURES = os.path.join(SKILL, "assets", "fixtures")
sys.path.insert(0, os.path.join(HERE, "lib"))
from common import load_yaml_module  # noqa: E402

yaml = load_yaml_module()
REQUIRED = ("id", "scenario", "type", "polarity", "severity", "input",
            "expected_behaviour", "expected_output", "pass_criteria")


def check(case, rc, out):
    crit = case["pass_criteria"]
    problems = []
    want = crit.get("exit_code")
    if want is not None:
        allowed = want if isinstance(want, list) else [want]
        if rc not in allowed:
            problems.append("exit %s, expected %s" % (rc, allowed))
    for s in crit.get("stdout_contains", []) or []:
        if s not in out:
            problems.append("missing %r" % s)
    for s in crit.get("stdout_not_contains", []) or []:
        if s in out:
            problems.append("unexpected %r" % s)
    for pat in crit.get("stdout_regex", []) or []:
        if not re.search(pat, out, re.M):
            problems.append("no match /%s/" % pat)
    return problems


def run_case(case, venv_py, verbose):
    work = tempfile.mkdtemp(prefix="aks-cicd-test-")
    env = dict(os.environ, SKILL=SKILL, FIX=FIXTURES,
               SAMPLE=os.path.join(SKILL, "assets", "examples", "sample-three-tier-app"),
               EXPECTED=os.path.join(SKILL, "assets", "examples", "expected-output"), WORK=work,
               PYTHON=venv_py, GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid")
    if case.get("mocks"):
        env["PATH"] = os.path.join(FIXTURES, "bin") + os.pathsep + env["PATH"]
    for k, v in (case.get("env") or {}).items():
        env[k] = str(v)
    script = (case.get("setup") or "") + "\n" + case["run"]
    t0 = time.time()
    try:
        p = subprocess.run(["bash", "-c", "set -o pipefail\n" + script], cwd=work, env=env,
                           capture_output=True, text=True, timeout=case.get("timeout", 120))
        rc, out = p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        rc, out = -1, "TIMEOUT"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    problems = check(case, rc, out)
    if verbose or problems:
        sys.stdout.write("\n----- %s output (exit %s) -----\n%s\n" % (case["id"], rc, out.strip()[-3000:]))
    return problems, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite")
    ap.add_argument("--id")
    ap.add_argument("--report")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    venv_py = sys.executable

    rows, manual, failures, bad_defs = [], [], 0, []
    for path in sorted(glob.glob(os.path.join(TESTS, "test-*.yaml"))):
        suite = yaml.safe_load(open(path))
        name = suite.get("suite", os.path.basename(path))
        if args.suite and args.suite != name:
            continue
        for case in suite.get("cases", []):
            if args.id and case.get("id") != args.id:
                continue
            missing = [k for k in REQUIRED if k not in case]
            if case.get("type") == "automated" and "run" not in case:
                missing.append("run")
            if missing:
                bad_defs.append("%s: missing %s" % (case.get("id", "?"), ", ".join(missing)))
                continue
            if case["type"] == "behavioral":
                manual.append((name, case))
                continue
            problems, dur = run_case(case, venv_py, args.verbose)
            status = "PASS" if not problems else "FAIL"
            failures += bool(problems)
            rows.append((name, case["id"], case["polarity"], case["severity"], status,
                         case["scenario"], "; ".join(problems), dur))

    print("\n%-12s %-12s %-8s %-9s %-5s %s" % ("SUITE", "ID", "POLARITY", "SEVERITY", "RESULT", "SCENARIO"))
    for r in rows:
        print("%-12s %-12s %-8s %-9s %-5s  %s%s" % (r[0], r[1], r[2], r[3], r[4], r[5],
                                                   ("  <-- " + r[6]) if r[6] else ""))
    passed = sum(1 for r in rows if r[4] == "PASS")
    print("\nAUTOMATED: %d passed, %d failed, %d total" % (passed, failures, len(rows)))
    print("BEHAVIORAL (agent-level, evaluate separately): %d" % len(manual))
    for b in bad_defs:
        print("INVALID CASE DEFINITION: " + b)

    if args.report:
        lines = ["# Validator results", "", "Automated: %d passed, %d failed, %d total. Behavioral: %d (not run here)."
                 % (passed, failures, len(rows), len(manual)), "",
                 "| Suite | ID | Polarity | Severity | Result | Scenario | Notes |", "|---|---|---|---|---|---|---|"]
        lines += ["| %s | %s | %s | %s | %s | %s | %s |" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6] or "")
                  for r in rows]
        lines += ["", "## Behavioral cases", "", "| Suite | ID | Scenario | Expected behaviour |", "|---|---|---|---|"]
        lines += ["| %s | %s | %s | %s |" % (n, c["id"], c["scenario"], " ".join(str(c["expected_behaviour"]).split()))
                  for n, c in manual]
        with open(args.report, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        print("REPORT: %s" % args.report)
    return 1 if failures or bad_defs else 0


if __name__ == "__main__":
    sys.exit(main())
