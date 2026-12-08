# Client A — CI/CD standards (example)

- GitHub Actions only. OIDC federated credentials per environment; no stored secrets for Azure login.
- Environments `staging` and `prod` need reviewers in GitHub environment protection rules.
- Actions pinned to a full commit SHA.
