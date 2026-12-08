# master-devops-agent

A Claude Code plugin that takes an existing app and gets it ready to deploy on Azure, AWS or GCP.

It reads the code, asks only what it can't work out, recommends a service (with an alternative and an advanced option), then writes the Dockerfile, IaC, pipeline and — only if you pick AKS/EKS/GKE — Kubernetes/Helm files. Everything is validated before it's handed over. It does not deploy anything unless you authorise that exact environment.

It can also investigate failed pipelines and broken workloads, read-only.

## Install

```
/plugin marketplace add Ranjith-Sigmoid/cicd-ai-skill
/plugin install master-devops-agent@cicd-ai-skill
```

Already had the old `cicd-skills` plugin from this repo? Run `/plugin marketplace update cicd-ai-skill`, then `/plugin uninstall cicd-skills@cicd-ai-skill` and install the new one. The old gating-aks-pipelines skill is in the git history (commit 7570d68).

Needs Python 3 and either PyYAML + jsonschema or [uv](https://docs.astral.sh/uv/). Lint tools (terraform, helm, actionlint, hadolint, kubeconform, tflint...) are used when present and reported as `blocked` when not.

Optional external skills (azure, aws-core, devops-skills, google skills, OpenSRE) are listed in [docs/external-skill-registry.md](docs/external-skill-registry.md). The agent asks before using each one.

## Use

In your app repo:

```
/master-devops-agent:master-devops-agent . example-client-a
```

or just ask: "deploy this app to Azure", "why is my pod in CrashLoopBackOff?".

## Permissions

| | Asked separately |
|---|---|
| A | read the repo |
| B | use an external skill (each skill on its own) |
| C | install anything |
| D | write files in the repo |
| E | read from your cloud / cluster / CI |
| F | provision or deploy (per environment, prod always on its own) |

Decisions are stored in `.devops/deployment-plan.yaml` and `.devops/consent-log.md`.

## Clients

Each client has a folder in `clients/` with a config and its standards. A plan only ever uses one client's rules. Keep real client profiles out of this repo with `DEVOPS_CLIENTS_DIR=/path/to/clients`. Never put secrets in them; the loader rejects files that look like they contain one.

## Tests

```
bash tests/run_tests.sh
claude plugin validate . --strict
```

More detail: [docs/architecture.md](docs/architecture.md).
