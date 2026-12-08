---
name: application-codebase-analyzer
description: Read-only analysis of an application repository for deployment planning. Detects language, framework, entry points, build/run/test commands, ports, env vars, databases, caches, queues, workers, scheduled jobs, monitoring, auth, serverless handlers, OS dependencies and existing Dockerfile/Compose/Kubernetes/Helm/Terraform/CI files, and classifies the app (monolith, microservices, event-driven, serverless, API, batch). Use before recommending infrastructure or when asked "what does this app need to deploy". Never modifies files.
argument-hint: "[repo path]"
---

# Application codebase analyzer

Read-only. Never edit, create or delete files in the repo while analysing.

1. Run the scanner:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/analyze_codebase.py" <repo>
   ```
   It prints JSON: `detected` (each value with evidence files), `services`, `existing_deployment_config`, `inferred` (traits with reasons), `gaps`.
2. Confirm by reading the cited files: entry point, manifests, existing Dockerfile, IaC, pipelines. Scanner hits in tests, docs or vendored code are not facts; drop them.
3. Look for what a scanner misses:
   - start scripts and Procfiles that change the run command
   - config files (`config/*.yaml`, `appsettings.json`, `application.properties`) for ports, DB hosts, queue names
   - README deploy notes
   - monorepo layout: which folders deploy separately
4. Classify the architecture from evidence: monolith, microservices, event-driven, serverless, API, web, background processing, batch. A repo can have several traits.

Output to the caller in this shape:

```
Detected (from files)
- Language/runtime: Node.js 20 (package.json engines)
- Framework: Express (package.json)
- Run: npm start → node server.js (package.json)
- Port: 3000 default, PORT env (server.js:7)
- Database: PostgreSQL via pg (package.json); DATABASE_URL (server.js:4)
- Existing deployment files: none
Assumed (confirm)
- Single deployable service
- Stateless; no file storage
Missing (ask)
- Expected traffic, environments
Risks
- .env committed (contents not read)
```

Rules: say "detected" only with a file to point at. Secret-like variable names are listed by name; never print values from `.env` or config files.
