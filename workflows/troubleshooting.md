# Troubleshooting workflow

1. Identify the affected component: CI/CD run, container build, Kubernetes workload, cloud service, application.
2. Collect what the user already has: error text, run URL or ID, namespace/pod, environment, recent change.
3. Propose diagnostics as a list of exact read-only commands and the access they need (E). Ask once.
4. Choose the investigator:
   - Default: native read-only diagnostics (kubectl get/describe/logs --previous/events; gh run view --log-failed; az/aws/gcloud describe and log queries).
   - Optional: OpenSRE CLI, only if installed and configured, and only after its own consent (B). Explain that it sends evidence to its own LLM provider and may send telemetry unless `OPENSRE_NO_TELEMETRY=1`.
     `opensre --json ask --ephemeral "<question>"` — never `--allowed-tool`, never `--dangerously-bypass-approvals` (the guard denies both).
   - Other registered helpers with consent: devops-skills:k8s-debug (read-only parts), azure:azure-diagnostics, aws-core:aws-observability, google-skills:gke-workload-troubleshooting.
5. Analyse the evidence and write the report:
   - Problem summary
   - Affected component
   - Root cause (or "not proven" with the most likely causes ranked)
   - Supporting evidence (command + relevant output lines)
   - Impact assessment
   - Recommended solution
   - Remediation steps (exact commands or file diffs)
   - Validation results (how to confirm the fix; what was already checked)
6. Stop. Remediation is a separate request. Restarts, rollbacks, config changes and deletes need F for that environment.
