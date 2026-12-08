# User consent policy

Six permissions. Each is asked for on its own; one never implies another.

| | Permission | Covers | Default |
|---|---|---|---|
| A | Inspect the local codebase | read-only scan, reading files | asked once at start |
| B | Use an external specialist skill | invoking a skill from another plugin | per skill |
| C | Install an external skill or dependency | plugin installs, pip/npm/brew, curl \| bash, provider downloads | per install |
| D | Generate or modify local files | writing Dockerfiles, IaC, pipelines, `.devops/` | asked before phase 8 |
| E | Access external services or cloud | az/aws/gcloud/kubectl/gh reads, terraform plan, what-if, server-side lint | per service |
| F | Provision, deploy or modify infrastructure | apply, deploy, create, delete, restart, push | per environment and exact command |

How to ask for B (one question per round, multiSelect):

```
Question: "Which external skills may I use for this plan?"
Options (one per skill, from plan_skills.py):
  label: devops-skills:github-actions-generator
  description: Writes .github/workflows/deploy.yml. Operations: read repo, write files. Source akin-ozer/cc-devops-skills @276af75.
```

Before the question, show a short table per skill: purpose, what it will do, files it touches, whether it installs anything, whether it needs cloud access, and where it comes from (repo + commit).

Record every answer with `consent.py skill <plan> <id> approved|declined`. Check with `consent.py check <plan> skill <id>` right before invoking. A new skill discovered later needs a new question.

Rules:

- Never invoke an external skill without its own approval.
- Never install or run third-party code silently. Installing a plugin the user approved to *use* is still C.
- Never access a cloud account, cluster or CI system without E.
- Never provision, deploy, change production, restart services or delete anything without F, given for one environment and the exact commands (`consent.py authorize`).
- Internal orchestration (analysis scripts, validators, plan files) needs no external-skill consent; writing files still needs D.
- If a skill is unavailable, say why and ask whether to use an alternative.

The PreToolUse guard (`hooks/guard.py`) backs this up: external skills, installs, mutating cloud commands and mutating MCP tools trigger a confirmation prompt even if the skill text is ignored.
