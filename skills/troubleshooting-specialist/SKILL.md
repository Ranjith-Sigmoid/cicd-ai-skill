---
name: troubleshooting-specialist
description: Investigates failed deployments and runtime problems read-only — failed GitHub Actions or Azure DevOps runs, container build failures, Kubernetes CrashLoopBackOff, ImagePullBackOff, Pending pods, failing probes, App Service / Container Apps / ECS / Lambda / Cloud Run errors — collects evidence, finds the root cause and writes a findings report with recommended remediation. Never remediates. Can use OpenSRE as an optional investigator with separate consent.
argument-hint: "[symptom or run id or namespace/pod]"
---

# Troubleshooting specialist

Workflow: `${CLAUDE_PLUGIN_ROOT}/workflows/troubleshooting.md`. Investigation and remediation are separate; you only investigate.

## Steps

1. Restate the symptom, component and environment. Ask only for what you cannot find (run id, namespace, resource name).
2. Show the exact read-only commands you plan to run and what they touch. Ask once for permission E (cloud/cluster access) if the commands reach a cluster, cloud API or CI service. Local files only → A is enough.
3. Collect evidence with the bundled read-only collectors (they print, never change anything):
   - Kubernetes: `bash ${CLAUDE_SKILL_DIR}/scripts/collect_k8s.sh <namespace> [label-selector or pod] [--context NAME]`
   - GitHub Actions: `bash ${CLAUDE_SKILL_DIR}/scripts/collect_gha.sh <run-id> [--repo owner/name]`
   - Azure DevOps: `az pipelines runs show --id <id>` and `az pipelines runs artifact list`, logs via the run's web URL
   - Cloud services: `az containerapp logs show`, `az webapp log tail` (bounded with timeout), `aws ecs describe-services` / `describe-tasks` (stoppedReason), `aws logs tail --since 1h`, `gcloud run services describe`, `gcloud logging read --limit 100`
4. Match against [references/known-failures.md](references/known-failures.md). Prove the cause with evidence lines, or say "not proven" and rank candidates.
5. Optional helpers, each only after its own approval (B) recorded with `consent.py skill`:
   - `opensre:investigate` — external CLI. Before asking, tell the user: it sends evidence to its configured LLM provider; telemetry is on unless `OPENSRE_NO_TELEMETRY=1`; it is alpha. Run `OPENSRE_NO_TELEMETRY=1 opensre --json ask --ephemeral "<question with evidence summary>"`. Exit codes: 0 done, 1 failure, 2 bad args, 3 tool denied, 4 needs input — report non-zero honestly. Never pass `--allowed-tool` or `--dangerously-bypass-approvals`.
   - `devops-skills:k8s-debug`, `azure:azure-diagnostics`, `aws-core:aws-observability`, `google-skills:gke-workload-troubleshooting` — use only their read-only parts.
6. Write the report with [references/report-template.md](references/report-template.md). If D is granted, save it as `.devops/incidents/<yyyy-mm-dd>-<slug>.md`.
7. Stop. Offer the remediation as a next step that needs its own approval (F for that environment when it changes anything running: restart, rollback, scale, apply, config change).

## Never

`kubectl delete/rollout restart/scale/apply/edit/exec`, `helm rollback`, `gh run rerun`, `az ... restart`, `aws ecs update-service`, or any write — during investigation.
