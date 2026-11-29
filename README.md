# cicd-ai-skill

CI/CD agent skills for Claude Code, from the Data Ops agent skills workshop (Station D:
CI/CD setup, git in the cloud).

Agents generate, validators decide, humans approve.

## Skills

| Skill | Use it when | What it produces |
|---|---|---|
| [gating-pipelines](skills/gating-pipelines/SKILL.md) | Any repo needs a CI/CD workflow, or an existing workflow must be checked | One workflow that runs lint and tests on every push and pull request and gates the deploy job behind the tests. It is validated with actionlint plus a gate check before any pull request opens. |
| [deploying-to-aks](skills/deploying-to-aks/SKILL.md) | A microservices app must go to an existing AKS cluster | Repo inventory, Dockerfiles (with approval), `ci-cd.yml` (lint → test → build/scan/push → deploy-dev / promote), Helm chart, per-environment values, a pre-deploy gate, an approved deploy and post-deploy checks. Its workflow passes the same gate. |

Both skills share one validator for workflows. actionlint proves the file is valid GitHub
Actions, and the gate check proves it gates: tests on every push, lint on every PR, every
deploy job `needs:` the tests and waits for an environment, and no secret is read by name.

## Install

You need [Claude Code](https://code.claude.com), git, curl and Python 3.8+ on macOS or Linux.
Nothing else: on first use the skill sets up PyYAML and fetches a pinned, checksum-verified
[actionlint](https://github.com/rhysd/actionlint) release into `~/.cache/gating-pipelines/`.
If actionlint is already installed (for example `brew install actionlint`), that copy is used.

**As a plugin (recommended).** In Claude Code:

```
/plugin marketplace add Ranjith-Sigmoid/cicd-ai-skill
/plugin install cicd-skills@cicd-ai-skill
```

Or from a terminal:

```bash
claude plugin marketplace add Ranjith-Sigmoid/cicd-ai-skill
claude plugin install cicd-skills@cicd-ai-skill
```

To update later: `claude plugin marketplace update cicd-ai-skill`.

**As a plain skill folder.** Copy it into your personal skills, or into a repo's
`.claude/skills/` so everyone working in that repo gets it:

```bash
git clone https://github.com/Ranjith-Sigmoid/cicd-ai-skill.git
cp -R cicd-ai-skill/skills/gating-pipelines cicd-ai-skill/skills/deploying-to-aks ~/.claude/skills/
```

## Use

Open Claude Code in the repository that needs a pipeline and ask, for example:

> Set up a CI pipeline for this repo that gates deploy on tests.

To call a skill directly, use `/cicd-skills:gating-pipelines` or
`/cicd-skills:deploying-to-aks` (plugin install), or `/gating-pipelines` and
`/deploying-to-aks` (folder install). For AKS, ask for example: "Set up CI/CD for this repo
on our existing AKS cluster."

The skill scans the repo, shows the CI spec for you to confirm, writes
`.github/workflows/ci.yml`, validates it, and asks before opening a pull request. It never
merges or deploys.

## Validate without the agent

```bash
cd skills/gating-pipelines
bash scripts/validate.sh path/to/workflow.yml   # actionlint + gate check
bash scripts/run_eval.sh                        # the evaluation: must end "EVAL: PASS"
cd ../deploying-to-aks && bash scripts/run-validators.sh   # 103 automated cases, 0 failed
```

The worked example is a deploy job that lost its `needs:` line. actionlint passes it,
the gate check rejects it, and the one-line fix restores the gate:

```bash
bash scripts/validate.sh assets/fixtures/worked-example/before.yml   # VALIDATOR: FAIL (GATE-NEEDS)
bash scripts/validate.sh assets/fixtures/worked-example/after.yml    # VALIDATOR: PASS
```
