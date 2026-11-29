# Docker guidelines

## Review checklist (existing Dockerfiles)

| Check | Rule ID | Why |
|---|---|---|
| Starts with FROM; known instructions only | DF001/DF002 | Syntax |
| Base image pinned to a version (digest for prod) | DF003 | Reproducible builds, no surprise upgrades |
| Final stage runs as a numeric non-root USER | DF004 | `runAsNonRoot` can only be verified with a numeric UID |
| No secrets in ENV/ARG/RUN; no `.env` or keys copied | DF005/DF014 | Image layers are readable by anyone who can pull |
| COPY instead of ADD; no remote ADD | DF006 | Predictable contents |
| `.dockerignore` excludes .git, .env, node_modules, build output | DF007 | Smaller context, no leaked files |
| Multi-stage when compilers or bundlers are needed | DF008 | Smaller attack surface |
| apt with `--no-install-recommends` and cleaned lists | DF009 | Size |
| No `curl \| sh` | DF010 | Supply-chain risk |
| Exec-form CMD/ENTRYPOINT | DF013 | PID 1 receives SIGTERM for graceful shutdown |

`scripts/validate-docker.sh` enforces these. hadolint runs too when installed.
HEALTHCHECK is optional on AKS because Kubernetes probes replace it.

## Generating a Dockerfile: evidence required

| Placeholder | Evidence |
|---|---|
| Runtime version | `engines.node`, `.nvmrc`, `.python-version`, `<java.version>`, `go.mod`, `<TargetFramework>`. If none is declared, ask, or use the current LTS and say so. |
| Install command | Lockfile type (`npm ci` needs package-lock.json) |
| Build command / output dir | `scripts.build` and its tool config (vite `dist/`, CRA `build/`, `tsc` outDir) |
| Start command / entry | `scripts.start`, `main`, Procfile, `uvicorn app.main:app` in README/scripts, Spring Boot jar |
| Port | `listen(...)`, `PORT` default, `server.port`, compose `ports`, existing EXPOSE |

If something can't be traced to the repo, ask. Don't guess. Base images (nginx,
distroless, JRE) have no repo evidence: use the current supported stable tag, ask
whether the org has an approved base-image registry, and list the choice as "proposed"
in your summary.

## Stack notes

- **Node backend:** `npm ci --omit=dev` in a deps stage. Copy only the runtime output.
  If there's no build step (plain JS), copy the source instead of `__BUILD_OUTPUT_DIR__`
  and delete the build stage.
- **SPA frontend:** build with Node and serve with `nginxinc/nginx-unprivileged` on 8080
  with `nginx-spa.conf` (SPA fallback and `/health`). Build-time env (`VITE_*`,
  `REACT_APP_*`) is public and baked in, so it must never contain secrets. Per-environment
  API URLs are best handled by proxying `/api` through nginx to the backend Service, so
  one image works in every environment.
- **Python:** a venv in the build stage, copied to a slim runtime. Use gunicorn/uvicorn as
  the repo specifies.
- **Java:** Maven/Gradle build stage and a JRE runtime. Set `-XX:MaxRAMPercentage` so the
  JVM respects the container memory limit.
- **Go:** `CGO_ENABLED=0` static binary on `distroless/static:nonroot`.
- **.NET:** SDK build stage and an aspnet runtime with `USER $APP_UID` (.NET 8+).

## Chart compatibility

The Helm chart sets `readOnlyRootFilesystem: true` and mounts an emptyDir at `/tmp`. If a
service writes elsewhere (for example nginx cache dirs or uploads), add the path to
`tmpDirs` in its values instead of turning the read-only filesystem off.
