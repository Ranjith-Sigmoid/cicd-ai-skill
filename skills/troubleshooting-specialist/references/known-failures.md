# Known failures

| Symptom | Look at | Common causes |
|---|---|---|
| CrashLoopBackOff | `logs --previous`, `describe pod` (Last State, Exit Code) | exit 1 app error / missing env or secret; 137 OOMKilled → memory limit; 0 → process exits (wrong CMD); liveness probe too early |
| ImagePullBackOff / ErrImagePull | events | wrong tag, registry auth (AKS↔ACR attach, EKS node role ECR read, GKE AR reader), private endpoint DNS |
| Pending | events, `describe node` | insufficient cpu/memory, node selector/taints, PVC unbound, quota |
| Readiness probe failed | events, app port | wrong port/path, app binds 127.0.0.1, slow start → add startupProbe |
| CreateContainerConfigError | events | referenced ConfigMap/Secret/key missing |
| GHA: `Error: Login failed` OIDC | failed step log | federated credential subject mismatch (branch/environment), missing `id-token: write` |
| GHA: job skipped | run graph | `needs` job failed or `if` false |
| Docker build: `COPY failed` | build log | path outside context, .dockerignore excludes it |
| App Service: 503 / container didn't respond | log stream | `WEBSITES_PORT` vs listen port, startup command, app binds localhost |
| Container Apps: revision not ready | `az containerapp revision list`, system logs | target port, probe, image pull identity |
| ECS: tasks stop | `describe-tasks` stoppedReason | health check, `CannotPullContainerError`, secrets ARN permission on execution role |
| Lambda: timeout / init error | CloudWatch log | timeout too low, package missing deps, handler name |
| Cloud Run: container failed to start | revision logs | not listening on `$PORT`, startup > timeout |
| Terraform plan errors in CI | step log | backend auth, provider version pin, state lock |
