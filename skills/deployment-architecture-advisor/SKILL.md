---
name: deployment-architecture-advisor
description: Recommends the deployment service for an application on Azure (AKS, Container Apps, App Service, Functions, VMs), AWS (EKS, ECS with Fargate or EC2, App Runner, Lambda, EC2) or GCP (GKE, Cloud Run, App Engine, Cloud Functions, Compute Engine) from the codebase analysis and requirements. Gives a recommended, alternative and advanced option with reasons, limits, ops complexity, scalability, cost drivers, security, required files and lock-in. Does not default to Kubernetes. Use when choosing where to host an app or comparing services.
argument-hint: "[cloud] [analysis.json] [requirements.json]"
---

# Deployment architecture advisor

## Steps

1. Inputs: codebase analysis JSON, requirements JSON (keys in the script's `--help`), loaded client config. Cloud is required; ask if missing, never assume.
2. Run the scorer:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/recommend_service.py" --analysis <a.json> --requirements <r.json>
   ```
   It scores every service of that cloud from `${CLAUDE_PLUGIN_ROOT}/knowledge/services.json` and prints `recommended`, `alternative`, `advanced`, each with `why`, `against`, `warnings`, `required_artifacts`, `external_skills`, plus `evaluated` scores.
3. Apply the client profile: drop services not in `approved_services` (unless `"*"`). If the top pick is not approved, say so and promote the next approved one.
4. Sanity-check with judgement. The scorer is a first pass. Override only with a stated reason (e.g. "user said the team already runs EKS"). Never pick a service only because of the language.
5. Present to the user (below), then ask them to choose.

## How to present

One block per option:

```
Recommended: Azure App Service
Why: single Express API, Node runtime supported, moderate traffic, lowest ops (1/5)
Advantages: code deploy (no container needed), slots, built-in TLS/auth
Limitations: no scale to zero; poor fit for many services
Operational complexity: low · Scalability: scale out on plan instances
Infrastructure: plan, web app, identity, Key Vault refs, Log Analytics
Cost drivers: plan tier × instances, egress (no prices quoted)
Security: managed identity, VNet integration, private endpoints
Files: Terraform, app settings, pipeline (no Dockerfile unless custom container)
Lock-in: medium
```

Then Alternative and Advanced the same way, shorter. Mention services evaluated and dropped in one line each.

Then AskUserQuestion: accept recommended (Recommended), alternative, advanced, compare in detail. "Other" lets them name any supported service.

## Rules

- Kubernetes (AKS/EKS/GKE) is recommended only when the scorer or the user's requirements say so: explicitly required, existing cluster/manifests, many services with complex communication, or a team that already runs Kubernetes.
- Fargate is a compute option of ECS/EKS: present "Amazon ECS on Fargate", not "Fargate" alone.
- No prices. If the user asks for cost, fetch current official pricing pages, show the assumptions (region, size, hours, requests) and link the page.
- If the user's own choice has `preferred_service_warnings`, show them plainly and offer alternatives, then follow the user's decision.
- Record in the plan: `deployment.service`, `kind`, `compute_option`, `selected_by`, and the `recommendation` ids.
