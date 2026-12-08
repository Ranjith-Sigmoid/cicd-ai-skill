# Prerequisite collection

Ask only what is missing and mandatory. Use AskUserQuestion with 2–4 clickable options, recommended option first. Group at most four questions per round. Skip anything the analysis or client profile already answers.

Mandatory for every plan:

| Item | Skip when |
|---|---|
| Cloud provider | client profile allows exactly one cloud |
| Region | client profile approves exactly one region |
| Environments | client profile lists them |
| CI/CD platform | client profile allows exactly one |
| IaC language | client profile allows exactly one |
| Expected traffic and scaling | — |
| Public or private exposure | client profile sets default_exposure |

Ask when relevant:

- Kubernetes required? Team Kubernetes experience? (only if a Kubernetes service is in the running)
- Scale to zero / cost sensitivity / availability target
- Existing cloud resources to reuse (registry, network, cluster)
- Database / cache / broker: managed service or existing instance (only if the analysis found one)
- Domain and TLS (only for public web apps)
- Long-running work over 15 minutes (only if functions are in the running)
- Containerize? (only for PaaS/VM paths where it is optional)

Categories for completeness (application, cloud, workload, infrastructure, containerization, deployment, CI/CD, security, operations) are listed in the plan schema. Fill sensible defaults from the client profile and mark them as defaults in the summary.

Write answers to `.devops/requirements.json` using the keys `recommend_service.py` reads.
