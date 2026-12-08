---
name: docker-specialist
description: Creates or improves Dockerfiles, .dockerignore and Docker Compose files for an application from its real build process — multi-stage builds, minimal pinned base images, non-root user, build-time vs runtime config, no embedded secrets. Use when the selected deployment service runs containers (Container Apps, ECS, EKS, AKS, GKE, Cloud Run, App Runner) or the user asks for local Compose; skip when the service deploys code directly and no container is wanted.
argument-hint: "[service path]"
---

# Docker specialist

## When to run

Only if the plan has `containerization.required: true`, or the user asked for a Dockerfile/Compose. For App Service code deploys, Functions, Lambda zip, App Engine and VMs, containers are optional: do not create one unless chosen.

## Steps

1. Read the build facts from the analysis and the plan: language/runtime version, package manager and lock file, build command, run command, port, needed OS packages, env vars.
2. Existing Dockerfile? Improve it in place. Keep the user's structure; fix the findings (pin tag, add non-root user, multi-stage, cache-friendly copy order, remove secrets). Show a short list of what changed and why.
3. New Dockerfile: start from the matching pattern in [references/dockerfile-patterns.md](references/dockerfile-patterns.md). Adapt commands to what the repo actually uses (npm vs pnpm, gunicorn vs uvicorn, Maven vs Gradle). Base image tag pinned to a version (not `latest`); digest pinning when the client requires it.
4. Always write `.dockerignore` (`.git`, `node_modules`, `.venv`, `__pycache__`, `.env*`, `*.tfstate*`, `.terraform`, test output, `.devops`).
5. Config: build-time values as `ARG` only when not secret; runtime config through env vars set by the platform; secrets never in `ENV`, `ARG` or copied files — they come from the platform's secret store at runtime.
6. Compose (only when asked or the app is multi-container for local dev): app services with `build:`, backing services (postgres, redis, kafka) from pinned images, `env_file: .env.local` (gitignored) instead of inline secrets, healthchecks, named volumes.
7. External skills, only if approved: `devops-skills:dockerfile-generator` / `devops-skills:dockerfile-validator` (the validator may pip-install hadolint/checkov: that needs C).
8. Dependencies: when the image drops test/dev packages, check nothing at runtime relied on them through a transitive install (e.g. kombu's Redis transport needs `packaging`, which often arrives only with pytest). Prefer a lock file (`pip-compile`, `uv pip compile`, `poetry.lock`, `package-lock.json`); without one, pin the transitive packages the frameworks are sensitive to (kombu with celery, starlette with fastapi).
9. Health checks: the platform's probe is what counts — Container Apps / Kubernetes probes, ECS task-definition `healthCheck`, App Runner / Cloud Run / App Service health settings — and those platforms ignore the image's `HEALTHCHECK`. Configure the probe in IaC/manifests (infrastructure or kubernetes specialist). Add a Dockerfile `HEALTHCHECK` only for Compose, plain `docker run` or VMs, or when the user asks; write it in exec/JSON form (`CMD ["python", "-m", "app.healthcheck"]`), not shell form (hadolint DL3025).
   One image, several processes (api + worker): default `CMD` for the web process; the worker gets a command override on the platform. A `HEALTHCHECK` in a shared image must be role-aware (e.g. an `APP_ROLE` env var: worker → always healthy, or check the worker's own liveness).
10. Hand over to validation-specialist. Local build check (`docker build`) is optional and only with D; never `docker push` (that is F).
11. When Docker is available, smoke-run the image before calling it done, because tests alone miss runtime-only failures: start each process (`docker run --rm IMAGE` for web, the worker command for workers) with local backing services (postgres/redis containers on a throwaway network, throwaway credentials generated at run time), hit the health endpoint, run one real request through the worker, then remove what you started. Report it as a validation row: `local end-to-end` · passed / failed / not executed.

## Checklist

- [ ] Multi-stage when there is a build step
- [ ] Pinned base image version
- [ ] Non-root `USER`
- [ ] Dependencies copied before source for caching
- [ ] `EXPOSE` matches the app port; app listens on `0.0.0.0` and honours `PORT` where the platform sets it (Cloud Run, App Service, Container Apps)
- [ ] `HEALTHCHECK` only when the platform does not probe (Compose/VMs); platforms use their own probes
- [ ] No secrets in the image
