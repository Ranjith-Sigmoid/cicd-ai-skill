#!/usr/bin/env python3
"""The gate check: the rules actionlint does not know about.

actionlint proves a workflow is valid GitHub Actions. This script proves it
gates correctly. Every rule maps to one line of the scope statement:

  GATE-PUSH      tests run on every push (no branch or path filter on push)
  GATE-PR-LINT   pull requests trigger a lint job
  GATE-TEST      a job runs the tests
  GATE-DEPLOY    a deploy job exists
  GATE-NEEDS     every deploy job depends on a test job (directly or through needs)
  GATE-APPROVAL  every deploy job uses an environment, so a human approves it
  GATE-SECRETS   no step, job or workflow reads a secret by name

Usage: check_gate.py [--audit] [--allow-secret NAME]... <workflow.yml>...
  --audit              for existing repos: rules apply by workflow type. A workflow with a
                       deploy job gets all rules; one with tests but no deploy gets PUSH,
                       PR-LINT, TEST and SECRETS; any other gets SECRETS only.
  --allow-secret NAME  a reviewed exception for one named secret (e.g. a scanner token the
                       user accepted). It is reported as ALLOWED, never silently ignored.
Exit:  0 all rules pass, 1 a rule failed, 2 the file could not be read.
"""
import os
import re
import sys

try:
    import yaml
except ImportError:
    sys.stderr.write("PyYAML is required: run scripts/validate.sh, which sets it up.\n")
    sys.exit(2)

TEST_RE = re.compile(
    r"\b(npm (run )?test|yarn test|pnpm (run )?test|pytest|python -m pytest|go test|"
    r"mvn\b[^\n]*\b(test|verify)\b|gradlew? [^\n]*\btest\b|dotnet test|cargo test|make test|tox\b|nox\b)")
LINT_RE = re.compile(
    r"\b(actionlint|eslint|npm run lint|yarn lint|pnpm (run )?lint|ruff|flake8|pylint|black --check|"
    r"golangci-lint|go vet|checkstyle|spotless(Check)?|dotnet format|cargo clippy|make lint|hadolint)")
DEPLOY_RE = re.compile(
    r"(\bhelm (upgrade|install)\b|\bkubectl (apply|rollout|set image)\b|\bterraform apply\b|"
    r"\baz (webapp|functionapp|containerapp)\b|\baws (ecs|lambda|s3 sync)\b|\bgcloud (run|app) deploy\b|"
    r"\b(make|npm run|yarn|pnpm) deploy\b|[\w./-]*deploy[\w-]*\.sh\b|azure/(k8s|webapps)-deploy)", re.I)
TEST_JOB_NAME_RE = re.compile(r"^(unit[-_]?)?tests?([-_].*)?$|[-_]tests?$", re.I)
SECRET_RE = re.compile(r"\bsecrets\s*(\.\s*([A-Za-z_][A-Za-z0-9_]*)|\[\s*['\"]([^'\"]+)['\"]\s*\])")


def job_text(job):
    return yaml.safe_dump(job.get("steps") or [], sort_keys=False) if isinstance(job, dict) else ""


def has_test_step(job):
    """A step whose name says it runs tests (commands may come from config, e.g. eval "$CMD")."""
    steps = job.get("steps") if isinstance(job, dict) else None
    return any(isinstance(st, dict) and re.search(r"\b(unit[- ]?)?tests?\b", str(st.get("name", "")), re.I)
               for st in steps or [])


def needs_of(job):
    n = job.get("needs") if isinstance(job, dict) else None
    if n is None:
        return []
    return [n] if isinstance(n, str) else list(n)


def ancestors(jobs, jid, seen=None):
    seen = set() if seen is None else seen
    for parent in needs_of(jobs.get(jid, {})):
        if parent not in seen:
            seen.add(parent)
            ancestors(jobs, parent, seen)
    return seen


def triggers(doc):
    on = doc.get("on", doc.get(True))  # YAML 1.1 reads a bare `on` as True
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {t: None for t in on}
    return on if isinstance(on, dict) else {}


def check(path, allowed=(), audit=False):
    fails = []
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
        doc = yaml.safe_load(raw)
    except (OSError, yaml.YAMLError) as exc:
        print("[ERROR] %s cannot be read: %s" % (path, str(exc).splitlines()[0]))
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("jobs"), dict):
        print("[ERROR] %s is not a workflow (no jobs)" % path)
        return None
    jobs = doc["jobs"]
    on = triggers(doc)

    lint_jobs = [j for j, v in jobs.items() if "lint" in j.lower() or LINT_RE.search(job_text(v))]
    test_jobs = [j for j, v in jobs.items()
                 if TEST_RE.search(job_text(v)) or TEST_JOB_NAME_RE.search(j) or has_test_step(v)]
    deploy_jobs = [j for j, v in jobs.items()
                   if j not in test_jobs and j not in lint_jobs
                   and ("deploy" in j.lower() or (isinstance(v, dict) and v.get("environment"))
                        or DEPLOY_RE.search(job_text(v)))]
    kind = "cicd" if deploy_jobs else ("ci" if test_jobs else "other")
    pipeline_rules = not audit or kind != "other"
    deploy_rules = not audit or kind == "cicd"

    # GATE-PUSH: every push runs the workflow.
    if not pipeline_rules:
        pass
    elif "push" not in on:
        fails.append(("GATE-PUSH", "workflow", "no 'push' trigger, so pushes run no tests",
                      "add `push:` under `on:`"))
    else:
        push = on.get("push") or {}
        limits = [k for k in ("branches", "branches-ignore", "paths", "paths-ignore") if k in push]
        if "branches" in push and push["branches"] == ["**"]:
            limits.remove("branches")
        if limits:
            fails.append(("GATE-PUSH", "on.push", "filtered by %s, so some pushes run no tests" % ", ".join(limits),
                          "remove the filter (or use branches: ['**'])"))

    # GATE-PR-LINT: a pull request cannot open without lint running.
    if pipeline_rules and "pull_request" not in on:
        fails.append(("GATE-PR-LINT", "workflow", "no 'pull_request' trigger, so PRs are not linted",
                      "add `pull_request:` under `on:`"))
    if pipeline_rules and not lint_jobs:
        fails.append(("GATE-PR-LINT", "jobs", "no lint job (actionlint, eslint, ruff, go vet...)",
                      "add a lint job that runs actionlint and the repo's own linter"))
    for j in lint_jobs:
        cond = str((jobs[j] or {}).get("if", ""))
        if re.search(r"event_name\s*(==\s*['\"]push|!=\s*['\"]pull_request)", cond):
            fails.append(("GATE-PR-LINT", "jobs.%s" % j, "lint is skipped on pull requests (if: %s)" % cond,
                          "remove the condition"))

    # GATE-TEST
    if pipeline_rules and not test_jobs:
        fails.append(("GATE-TEST", "jobs", "no job runs the tests", "add a test job that runs the repo's test command"))

    # GATE-DEPLOY / GATE-NEEDS / GATE-APPROVAL
    if deploy_rules and not deploy_jobs:
        fails.append(("GATE-DEPLOY", "jobs", "no deploy job found", "add a deploy job gated by needs: [test]"))
    for d in deploy_jobs:
        anc = ancestors(jobs, d)
        if not anc & set(test_jobs):
            fails.append(("GATE-NEEDS", "jobs.%s" % d,
                          "does not depend on a test job (needs: %s)" % (", ".join(needs_of(jobs[d])) or "none"),
                          "add `needs: [%s]`" % (test_jobs[0] if test_jobs else "test")))
        if not (jobs[d] or {}).get("environment"):
            fails.append(("GATE-APPROVAL", "jobs.%s" % d, "no environment, so no human approval gate",
                          "add `environment: <name>` and protect it with required reviewers"))

    # GATE-SECRETS: no secret read by name, anywhere.
    for n, line in enumerate(raw.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for m in SECRET_RE.finditer(line):
            name = m.group(2) or m.group(3)
            if name in allowed:
                print("[ALLOWED] GATE-SECRETS line %d: '%s' read by name under a reviewed exception" % (n, name))
                continue
            fails.append(("GATE-SECRETS", "line %d" % n, "reads secret '%s' by name" % name,
                          "use OIDC (id-token: write), vars.*, or github.token instead"))
        if re.search(r"^\s*secrets:\s*inherit\b", line):  # aks-cicd:allow-secret (detection pattern)
            fails.append(("GATE-SECRETS", "line %d" % n, "passes all secrets to a called workflow (secrets: inherit)",
                          "pass nothing; use OIDC in the called workflow"))

    print("== %s" % path)
    if audit:
        print("   type: %s" % {"cicd": "CI/CD (deploys): all rules",
                                "ci": "CI only (tests, no deploy): push, PR-lint, test, secrets rules",
                                "other": "not a CI/CD workflow: secrets rule only"}[kind])
    print("   lint jobs: %s | test jobs: %s | deploy jobs: %s" % (
        ", ".join(lint_jobs) or "-", ", ".join(test_jobs) or "-", ", ".join(deploy_jobs) or "-"))
    for rule, where, what, fix in fails:
        print("[FAIL] %s %s: %s. Fix: %s" % (rule, where, what, fix))
    if not fails:
        print("[PASS] all gate rules hold")
    return fails


def main(argv):
    allowed, paths, audit = [], [], False
    it = iter(argv)
    for a in it:
        if a == "--audit":
            audit = True
        elif a == "--allow-secret":
            allowed.append(next(it, ""))
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 2
    total, unreadable = 0, False
    for p in paths:
        r = check(p, tuple(allowed), audit)
        if r is None:
            unreadable = True
        else:
            total += len(r)
    if unreadable:
        print("GATE CHECK: ERROR")
        return 2
    print("GATE CHECK: %s (%d failure%s)" % ("PASS" if total == 0 else "FAIL", total, "" if total == 1 else "s"))
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
