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
2. Edit `client-config.yaml`; set `client_id` to the folder name.
3. Fill in the standards files. Keep them short and factual.
4. Check it: `python3 scripts/load_client.py <client-id>`.

Rules:

- No secrets, passwords, keys or connection strings in any file here. The loader rejects files that look like they contain one.
- A real client's folder can live outside this repo. Point `DEVOPS_CLIENTS_DIR` at the parent folder.
