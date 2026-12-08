# Architecture

## Pieces

```
master-devops-agent (plugin)
├── skills/master-devops-agent        orchestrator: workflow, decisions, consent
├── skills/<8 specialists>            analyzer, advisor, docker, k8s/helm, cicd, infra, troubleshooting, validation
├── agents/<4 subagents>              deployment-architect, infrastructure-engineer, cicd-engineer, sre-troubleshooter
├── hooks/guard.py                    PreToolUse: asks on apply/deploy/install/external skill; denies bypass flags
├── scripts/                          deterministic logic (analysis, scoring, plan + consent, validation)
├── knowledge/                        service catalog (15 services) and external skill registry
├── schemas/                          deployment-plan JSON Schema
├── clients/                          one folder per client: config + standards (no secrets)
├── instructions/, workflows/         rules and per-cloud playbooks the skills load on demand
└── tests/                            fixtures + acceptance tests
```

Scripts make the decisions that need to be repeatable (what the code uses, which service scores best, whether a skill is approved, whether a file is valid). Skills tell Claude how to use them and talk to the user.

## Flow

```
analyse (A) → client profile → missing questions → recommend 3 options → user picks
 → plan (D) → per-skill consent (B, C, E) → specialists generate → validate → deliver
 → optional: authorize one environment (E+F) → run exactly the authorized commands
troubleshoot: evidence (A/E) → report → stop; remediation is a new request (F)
```

State lives in the app repo:

| File | Written by |
|---|---|
| `.devops/requirements.json` | master skill |
| `.devops/deployment-plan.yaml` | master skill, `consent.py`, `record_validation.py` |
| `.devops/consent-log.md` | `consent.py` (append-only) |
| `.devops/validation-report.json` | `validate_artifacts.py` |
| `.devops/DEPLOYMENT.md`, `.devops/incidents/*.md` | master skill, troubleshooting-specialist |

## Consent, three layers

1. Skill instructions: ask before each permission; one question per external skill.
2. `consent.py check`: the plan is the record; a skill runs only if it is approved there. `authorize` needs E, F, a planned environment and validation results with no failures. Dev authorization never covers prod.
3. `hooks/guard.py`: even if the first two are skipped, apply/deploy/delete, installs and external skills trigger a user prompt; `terraform apply -auto-approve` and OpenSRE bypass flags are denied.

The hook is a guardrail, not a security boundary: a command it does not recognise passes. Keep the user's Claude Code permission settings strict as well.

## Service choice

`recommend_service.py` scores every service of the chosen cloud against the analysis and requirements (traffic, scale to zero, Kubernetes need and team experience, OS dependencies, long requests, portability, cost sensitivity, existing platform, user preference). Kubernetes gets points only from real signals (required, many services with complex communication, existing cluster, team experience). The advisor filters by the client's approved services and explains the result; the user decides.

## Extending

- New service: add it to `knowledge/services.json` (kind, container, runtimes, fits, limits, artifacts, external_skills) and a row in the cloud's workflow file. The schema and scorer pick it up.
- New cloud: services with a new `cloud` value, a `workflows/<cloud>-deployment.md`, the cloud enum in the schema and recommender.
- New external skill: add the source and skill to `knowledge/external-skills.json` and `docs/external-skill-registry.md`.
- New client: copy `templates/client-config.yaml` into `clients/<id>/`, or keep client profiles outside the plugin with `DEVOPS_CLIENTS_DIR`.
