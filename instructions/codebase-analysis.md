# Codebase analysis

Run (read-only, permission A):

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/analyze_codebase.py" <repo> > .devops/codebase-analysis.json
```

The script never writes to the repo. If D is not granted yet, keep the JSON in memory or a temp folder instead of `.devops/`.

It reports, each with evidence (file paths):

- language, runtime and version, framework, package manager
- entry points; build, run and test commands
- ports, environment variables, secret-like variable names (names only)
- databases, caches, queues, workers, scheduled jobs, storage, external integrations
- monitoring/logging libraries, auth libraries
- serverless handlers, OS-level dependencies
- existing Dockerfile, Compose, Kubernetes, Helm, Terraform, Bicep, ARM, CloudFormation, CDK, Pulumi, serverless manifests, CI/CD files

and, separately under `inferred`, traits with reasons: monolith, microservices, event-driven, serverless, api/web, web-frontend, background-processing, scheduled-jobs, os-level-dependencies.

After the script:

1. Read the key files it points at (entry point, manifests, existing Dockerfile/IaC/pipelines) to confirm.
2. Summarise for the user in two lists: **Detected** (with file) and **Assumed** (needs confirmation).
3. Put `gaps` into the prerequisite questions.
