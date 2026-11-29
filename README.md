# cicd-ai-skill

CI/CD agent skills for Claude Code, from the Data Ops agent skills workshop (Station D:
CI/CD setup, git in the cloud).

Agents generate, validators decide, humans approve.

## Skills

| Skill | What it does |
|---|---|
| [gating-pipelines](skills/gating-pipelines/SKILL.md) | Generates a GitHub Actions workflow that runs lint and tests on every push and pull request and gates the deploy job behind the tests. It validates the workflow with actionlint plus a gate check before any pull request opens. |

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
cp -R cicd-ai-skill/skills/gating-pipelines ~/.claude/skills/
```

## Use

Open Claude Code in the repository that needs a pipeline and ask, for example:

> Set up a CI pipeline for this repo that gates deploy on tests.

To call the skill directly, use `/cicd-skills:gating-pipelines` (plugin install) or
`/gating-pipelines` (folder install).

The skill scans the repo, shows the CI spec for you to confirm, writes
`.github/workflows/ci.yml`, validates it, and asks before opening a pull request. It never
merges or deploys.

## Validate without the agent

```bash
cd skills/gating-pipelines
bash scripts/validate.sh path/to/workflow.yml   # actionlint + gate check
bash scripts/run_eval.sh                        # the evaluation: must end "EVAL: PASS"
```

The worked example is a deploy job that lost its `needs:` line. actionlint passes it,
the gate check rejects it, and the one-line fix restores the gate:

```bash
bash scripts/validate.sh assets/fixtures/worked-example/before.yml   # VALIDATOR: FAIL (GATE-NEEDS)
bash scripts/validate.sh assets/fixtures/worked-example/after.yml    # VALIDATOR: PASS
```
