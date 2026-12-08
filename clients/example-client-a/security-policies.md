# Client A — security policies (example)

- No public endpoints in staging or prod; ingress through the shared Application Gateway.
- Private endpoints for Key Vault, ACR, databases and storage.
- Managed identity for every workload; no client secrets.
- Container images scanned in CI; critical findings block the pipeline.
