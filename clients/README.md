# Client knowledge base

One folder per client. The master agent loads exactly one folder before it recommends or generates anything, and never mixes two.

```
clients/
  _default/            used when no client is named
  example-client-a/    fictional example: Azure, Terraform, GitHub Actions, private networking
  example-client-b/    fictional example: AWS, CloudFormation, Azure DevOps
```

Add a client:

1. Copy `example-client-a/` to `clients/<client-id>/` (lowercase, dashes).
2. Edit `client-config.yaml`; set `client_id` to the folder name and replace `display_name` and `aliases`.
3. Rewrite the standards files for this client, headings included. Keep them short and factual.
4. Check it: `scripts/run.sh load_client.py <client-id>`. It fails if a file still names another client.

Optional keys the validators use:

- `cicd.action_pinning: sha` — GitHub Actions must be pinned to commit SHAs (tag pins fail validation).
- `naming.env_codes` / `naming.region_codes` — short codes used in resource names, e.g. `staging: stg`, `westeurope: weu`. Needed when names would break Azure limits (Key Vault is 24 chars).
- `registry.naming` with `{env}` — one registry per environment; plans with a single registry get a warning.
- `aliases` — other names the client goes by, so copied content is caught in other clients' folders.

Rules:

- No secrets, passwords, keys or connection strings in any file here. The loader rejects files that look like they contain one.
- A real client's folder can live outside this repo. Point `DEVOPS_CLIENTS_DIR` at the parent folder.
