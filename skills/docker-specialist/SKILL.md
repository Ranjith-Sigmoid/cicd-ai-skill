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
8. Hand over to validation-specialist. Local build check (`docker build`) is optional and only with D; never `docker push` (that is F).

## Checklist

- [ ] Multi-stage when there is a build step
- [ ] Pinned base image version
- [ ] Non-root `USER`
- [ ] Dependencies copied before source for caching
- [ ] `EXPOSE` matches the app port; app listens on `0.0.0.0` and honours `PORT` where the platform sets it (Cloud Run, App Service, Container Apps)
- [ ] `HEALTHCHECK` only when the platform does not probe (Compose/VMs); platforms use their own probes
- [ ] No secrets in the image
