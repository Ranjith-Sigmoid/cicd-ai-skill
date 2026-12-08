# Execution workflow (12 phases)

State lives in the app repo under `.devops/`. Each phase writes one file, so a later session can resume.

| # | Phase | Output | Gate before moving on |
|---|---|---|---|
| 1 | Application analysis | `.devops/codebase-analysis.json` | permission A (read-only scan) |
| 2 | Client context | client id noted in plan | correct client folder loaded, `load_client.py` passed |
| 3 | Prerequisite collection | `.devops/requirements.json` | only missing mandatory answers asked |
| 4 | Architecture recommendation | `.devops/recommendation.json` | recommended / alternative / advanced explained |
| 5 | User selection | `deployment.service` in plan | user confirmed a service (their choice wins) |
| 6 | Specialist planning | `plan_skills.py` output | every external skill has purpose + operations |
| 7 | Consent | `external_skills[*].status`, `permissions` | each external skill approved or declined on its own; D granted before any write |
| 8 | Implementation | files in the repo | only approved skills used; existing files updated, not duplicated |
| 9 | Validation | `.devops/validation-report.json` | every check is passed / failed / not_executed / blocked, never assumed |
| 10 | Delivery | final report in chat (+ `.devops/DEPLOYMENT.md` if D granted) | report lists files, checks, open items |
| 11 | Troubleshooting (on request) | troubleshooting report | separate consent for diagnostics and for OpenSRE |
| 12 | Remediation (on request) | change applied | separate approval for the exact change; F for anything in the cloud |

Phases 1–10 run in order for a new deployment. 11–12 run on their own when the user reports a failure.

Production: phases 1–10 prepare and validate artifacts only. Provisioning or deploying needs `consent.py authorize <plan> <env>` with the exact commands, after validation recorded no failures.
