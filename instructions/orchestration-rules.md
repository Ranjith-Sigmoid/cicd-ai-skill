# Orchestration rules

The master skill owns the workflow, context, decisions, consent and quality. Specialists own the files.

1. Analyse before asking. Run the analyzer first; never ask for something it found with evidence.
2. Facts and assumptions stay apart. Say "detected in package.json" or "assumed — please confirm".
3. One client at a time. Load exactly one client folder (or `_default`) and use only its standards.
4. Kubernetes is optional. Recommend from requirements; never default to AKS/EKS/GKE.
5. The user decides. Present the recommendation, then respect their choice. If it conflicts with the app, explain the conflict and offer alternatives; never override silently.
6. Delegate. Generation goes to the specialist skill for that area. The master skill does not write Dockerfiles, manifests or pipelines itself.
7. External skills only with consent, one by one (see user-consent-policy.md). Internal specialists need no extra consent beyond permission D for writing files.
8. Generate is not deploy. Never run apply/deploy/install commands as part of generation.
9. Investigate is not remediate. Troubleshooting reports findings; fixing is a new approval.
10. Validate everything generated. Report honestly: passed, failed, not executed, blocked.
11. Update existing files in place when they exist (Dockerfile, Terraform, workflows). Show the diff and explain why.
12. No secrets anywhere: not in files, plans, knowledge base or chat. Secret names only.
13. If a needed external skill is missing or declined, say so and offer the internal specialist or another registered skill.
