# cicd-ai-skill

A Claude Code skill for CI/CD on Azure Kubernetes Service, from the Data Ops agent skills
workshop (Station D: CI/CD setup, git in the cloud).

Agents generate, validators decide, humans approve.

## gating-aks-pipelines

One skill, two modes:

| Mode | Ask Claude | What happens |
|---|---|---|
| **Create** | "Set up CI/CD for this repo on our existing AKS cluster." | Scans the repo, then creates the pipeline (`.github/workflows/ci-cd.yml`, Dockerfiles, Helm chart). It runs the gate on what it created, flags every issue, repairs and re-checks, then validates and deploys only with your approval. |
| **Audit** | "Scan this repo for gating issues." | Read-only. Checks every workflow in `.github/workflows/` and lists each gating issue with its fix. |

**The gate** is actionlint plus 7 rules:
- tests run on every push;
- lint runs on every pull request;
- every deploy job `needs:` the tests;
- every deploy job waits for an environment approval;
- no step reads a secret by name.

It runs on the generated pipeline before any pull request opens, again before deploy, and
inside the generated pipeline's own lint job on every push and pull request.

The generated pipeline:

```
lint + gate ─┐
plan ────────┴─> test (per service) ─> build · scan · push ─> deploy-dev   (push to main)
                       └──────────────────────────────────────> promote      (manual: sit/uat/prod)
```

The skill never creates or changes clusters, never invents commands, never handles secrets,
and never deploys without a READY report and your explicit approval. Every decision is a
clickable question, with "Other" to type your own answer.

## Install

You need [Claude Code](https://code.claude.com), git, curl and Python 3.8+ on macOS or Linux.
actionlint and PyYAML are set up automatically on first use (pinned, checksum-verified).
`helm`, `kubectl`, `az` and `docker` are used when present.

In Claude Code:

```
/plugin marketplace add Ranjith-Sigmoid/cicd-ai-skill
/plugin install cicd-skills@cicd-ai-skill
```

Or from a terminal:

```bash
claude plugin marketplace add Ranjith-Sigmoid/cicd-ai-skill
claude plugin install cicd-skills@cicd-ai-skill
```

Update later with `claude plugin marketplace update cicd-ai-skill`.

**As a plain folder** (personal, or in a repo's `.claude/skills/` for the whole team):

```bash
git clone https://github.com/Ranjith-Sigmoid/cicd-ai-skill.git
cp -R cicd-ai-skill/skills/gating-aks-pipelines ~/.claude/skills/
```

## Use

Open Claude Code in the application repo and ask in your own words (see the table above),
or call the skill directly: `/cicd-skills:gating-aks-pipelines` (plugin) or
`/gating-aks-pipelines` (folder).

## Run the gate without the agent

From `skills/gating-aks-pipelines`:

```bash
bash scripts/audit-repo.sh <repo>                         # audit an existing repo
bash scripts/validate-workflows.sh <workflow.yml>         # check one workflow
bash scripts/run-validators.sh                            # the evaluation: 0 failed
```

Worked example: a deploy job lost its `needs:` line. actionlint passes it, the gate
rejects it, and the one-line fix restores the gate.

```bash
bash scripts/validate-workflows.sh assets/fixtures/gate/worked-example/before.yml   # VALIDATOR: FAIL (GATE-NEEDS)
bash scripts/validate-workflows.sh assets/fixtures/gate/worked-example/after.yml    # VALIDATOR: PASS
bash scripts/audit-repo.sh assets/fixtures/gate/legacy-repo                          # AUDIT: FAIL (12 issues)
```

## What your platform team provides

The skill checks these, read-only, but never creates them:
- an AKS cluster with an attached ACR and a namespace;
- a GitHub Actions identity with OIDC federated credentials, AcrPush, AKS Cluster User and namespace write;
- the GitHub variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`,
  `AKS_RESOURCE_GROUP`, `AKS_CLUSTER_NAME`, `AKS_NAMESPACE` and `ACR_NAME`;
- GitHub environments (`dev`, `sit`, `uat`, `prod`) with required reviewers.

Details are in `skills/gating-aks-pipelines/references/aks-configuration.md`.
