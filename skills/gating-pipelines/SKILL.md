---
name: gating-pipelines
description: Generates a GitHub Actions workflow for a repository that runs lint and tests on every push and pull request and gates the deploy job behind the tests, then proves it with actionlint plus a gate check before any pull request opens. Use when a repo needs a CI/CD pipeline, a workflow must run tests on push, a deploy job must depend on tests, or an existing workflow must be checked for a missing needs gate or secrets read by name.
license: Proprietary. Internal Sigmoid Data Ops skill library.
compatibility: Requires git, curl and Python 3.8+ on macOS or Linux. PyYAML and a pinned, checksum-verified actionlint are set up automatically on first run (an installed actionlint is used if present). Targets GitHub Actions. Opening the pull request uses the gh CLI.
allowed-tools: Read Glob Grep Write Edit AskUserQuestion Bash(python3:*) Bash(bash:*) Bash(actionlint:*) Bash(git status:*) Bash(git diff:*) Bash(git log:*)
metadata:
  station: "D. CI/CD setup, git in the cloud"
  validator: "actionlint + scripts/check_gate.py"
  case-study: "references/seed-case.md"
---

# Gating pipelines

Agents generate, validators decide, humans approve. You write the workflow; the
validator decides whether it ships; a human approves the pull request and every deploy.
All paths below are relative to this skill's directory.

## Scope (observable outcomes)

For one repository, produce one workflow file such that:

1. Every push, to any branch, runs the tests.
2. Every pull request runs lint (actionlint on the workflows, plus the repo's own linter).
3. The deploy job depends on the test job through `needs:` and runs only on pushes to the default branch.
4. The deploy job uses a GitHub environment, so a reviewer approves each deploy.
5. No step, job or workflow reads a secret by name. Cloud auth uses OIDC.
6. `scripts/validate.sh` exits 0 on the file before any pull request opens.

## Non-goals (refuse these)

- Deploying, or running the deploy command yourself.
- Merging the pull request, or pushing to the default branch.
- Creating cloud resources, environments, reviewers, secrets or branch protection.
- CI systems other than GitHub Actions. If the repo uses another, say so and stop.
- Inventing build, test, lint or deploy commands. Only what the repo declares.
- Rewriting an existing workflow without showing the diff and getting a yes.

## Boundaries

- **Always:** run `scripts/validate.sh` on the workflow before showing it as done. Read
  every failure in full, fix only what it names, and re-run.
- **Ask first** (with AskUserQuestion; recommended option first, the tool adds "Other"):
  the deploy command when the repo has none, replacing or editing an existing workflow,
  creating the branch and opening the pull request.
- **Never:** reference `secrets.*` (unless the user accepts a named exception: `validate.sh --allow-secret NAME`, reported as ALLOWED), use `secrets: inherit`, remove the `needs:` gate to
  make something pass, skip actionlint, or run a deploy.

## Method

1. **Scan the repo.** `python3 scripts/scan_repo.py <repo>`. It prints the CI intent as a
   JSON spec: components, install/lint/test commands with the file each came from,
   the default branch, any deploy command found, existing CI, and gaps. Exit 3 means
   nothing testable was found: ask where the code is.
2. **State the intent as a spec, and confirm it.** Show the user a short table built from
   the spec: component, test command, lint command, evidence, deploy command, environment.
   Ask with AskUserQuestion:
   - "Use this CI spec?" → *Use it (Recommended)* · *Change a command* · *Stop*
   - If `deploy.command` is null: "No deploy command was found in the repo." →
     *I'll type it (Recommended, via Other)* · *Render a placeholder step that stops loudly* · *Stop*
   - If `.github/workflows/` already has files: "Existing workflows found: <list>." →
     *Add ci.yml alongside them (Recommended)* · *Show me the diff to replace one* · *Stop*
   Save the confirmed spec to a temporary file outside the repo.
3. **Render.** `python3 scripts/render_workflow.py --spec <spec.json> --out <repo>/.github/workflows/ci.yml [--deploy-cmd '<cmd>' | --deploy-cmd PLACEHOLDER]`.
   It refuses to overwrite an existing file. Pass `--force` only after the user agreed to the diff.
4. **Validate, then repair.** `bash scripts/validate.sh <repo>/.github/workflows/ci.yml`.
   On failure: quote the failing line, make the smallest change that fixes it, re-run.
   Stop after 5 rounds and report what still fails. Exit 2 means actionlint couldn't be
   installed or fetched (for example, offline). Report "not validated" and tell the user how
   to install it; never call it passed.
5. **Open the pull request for human approval.** Ask first: "Validator passed. Open a pull
   request?" → *Create a branch and open the PR (Recommended)* · *Leave the file uncommitted* · *Show the file*.
   On yes: `git switch -c ci/gated-pipeline`, commit only the workflow file, push the branch,
   `gh pr create`. Put the validator output in the PR body. Never merge.

To check an existing workflow instead of generating one, run step 4 on it and report.

## The validator

`scripts/validate.sh <workflow.yml>` runs, in order:

1. **actionlint**: syntax, expressions, unknown jobs in `needs:`, shell issues. Mandatory.
   If it isn't installed, `scripts/get_actionlint.sh` fetches the pinned official release
   into `~/.cache/gating-pipelines/` and checks its SHA-256 before use.
2. **`scripts/check_gate.py`**: the rules actionlint doesn't know, one per scope line:
   GATE-PUSH, GATE-PR-LINT, GATE-TEST, GATE-DEPLOY, GATE-NEEDS, GATE-APPROVAL, GATE-SECRETS.
   Details and fixes are in `references/gate-rules.md`.

Exit 0 means both passed. Any other exit means the workflow does not ship.

## Worked example

`assets/fixtures/worked-example/before.yml` is a valid workflow whose deploy job lost
its `needs: [test]` line. actionlint passes it. The gate check rejects it:

```
[PASS] actionlint
[FAIL] GATE-NEEDS jobs.deploy: does not depend on a test job (needs: none). Fix: add `needs: [test]`
VALIDATOR: FAIL
```

Restoring that one line (`after.yml`) passes both. That rejection is what this skill is for.

## Evaluation

`bash scripts/run_eval.sh` runs the worked example, one failing fixture per rule, the secret exception, and a
full scan, render and validate on `assets/fixtures/sample-repo`. It must end `EVAL: PASS`.

## Report

End with: the workflow path, the spec table, the validator result (PASS, or each
remaining failure), what the user must set up (environment reviewers, the OIDC trust for
the deploy target, branch protection with `lint` and `test` as required checks), and the
pull request link if one was opened.
