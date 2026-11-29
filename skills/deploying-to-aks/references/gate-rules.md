# Gate rules

`scripts/lib/check_gate.py` (run by `scripts/validate-workflows.sh`) enforces one rule per line of the scope. actionlint runs first
and catches what these rules assume is already valid: syntax, expressions, and `needs:`
entries that point at a job that doesn't exist.

| Rule | Fails when | Fix |
|---|---|---|
| GATE-PUSH | No `push` trigger, or `push` has `branches`, `branches-ignore`, `paths` or `paths-ignore` (except `branches: ['**']`) | Plain `push:` |
| GATE-PR-LINT | No `pull_request` trigger; no lint job; or the lint job's `if:` skips pull requests | Add `pull_request:` and a lint job that runs actionlint plus the repo linter |
| GATE-TEST | No job runs a recognised test command (npm/yarn/pnpm test, pytest, go test, mvn verify/test, gradle test, dotnet test, cargo test, make test, tox) | Add a test job with the repo's command |
| GATE-DEPLOY | No deploy job (a job named `deploy*`, with an `environment`, or running a deploy command) | Add a deploy job |
| GATE-NEEDS | A deploy job doesn't depend on a test job, directly or through other jobs' `needs:` | `needs: [test]` |
| GATE-APPROVAL | A deploy job has no `environment:` | `environment: production`, and protect it with required reviewers in GitHub |
| GATE-SECRETS | Any `secrets.NAME`, `secrets['NAME']` or `secrets: inherit` outside comments | OIDC (`permissions: id-token: write`), `vars.*` for non-secret values, `github.token` for the repo token |

## Why each rule exists

- **GATE-NEEDS** is the one actionlint can't see. A deploy job without `needs:` is valid
  YAML and valid Actions, but it runs in parallel with the tests and ships broken code.
- **GATE-SECRETS** is stricter than "no hardcoded secrets". A workflow that never reads a
  secret by name can't leak one through logs or a compromised action, and it forces OIDC.
- **GATE-PUSH** is there because path or branch filters quietly turn "tests on every push"
  into "tests on some pushes".
- **GATE-APPROVAL** keeps the human in the loop: the environment's required reviewers
  approve each deploy, and the agent never holds production credentials.

## Detection limits

Jobs are classified by name and by the commands in their steps. A job that both lints and
tests counts for both. A test command hidden inside a script (`./ci/run-all.sh`) isn't
recognised. Either name the job `test` with a recognised command inside, or call the test
tool directly in the step.
