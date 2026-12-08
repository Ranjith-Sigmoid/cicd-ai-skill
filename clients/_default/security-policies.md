# Generic security policies

- No secrets in code, images, IaC, pipeline YAML or this knowledge base. Reference secrets by name from the cloud secret store.
- CI/CD authenticates to the cloud with OIDC / workload identity federation, not stored keys, where the platform supports it.
- Containers run as a non-root user. Images come from a private registry.
- Least-privilege identities per workload.
- Production changes need a named approver.
