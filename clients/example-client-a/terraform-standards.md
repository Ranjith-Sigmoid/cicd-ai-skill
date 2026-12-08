# Client A — Terraform standards (example)

- Terraform >= 1.5, azurerm provider pinned with `~>`.
- Remote state in the platform subscription; one state per app per environment.
- Modules from the client's internal registry where one exists.
- `terraform fmt`, `validate` and `tflint` must pass before a PR merges.
