# Client B — security policies (example)

- Secrets in AWS Secrets Manager, referenced by ARN name in task definitions.
- Least-privilege task roles; no wildcard actions on production resources.
- Public ALB allowed for customer-facing APIs; WAF required in prod.
