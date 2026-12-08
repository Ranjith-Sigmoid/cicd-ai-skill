# AWS deployment workflow

| Service | Generate | Do not generate | External skills (with consent) |
|---|---|---|---|
| ECS (Fargate or EC2) | IaC (Terraform or CloudFormation): ECR, cluster, task definition, service, ALB, security groups, task + execution roles, autoscaling, log group; Dockerfile; pipeline | Helm, Kubernetes YAML | aws-core:aws-containers, aws-core:aws-iam, aws-core:aws-networking |
| EKS | IaC (cluster, node groups or Fargate profiles / Auto Mode, IRSA or Pod Identity, ECR), Dockerfile, manifests or Helm, ingress (ALB controller), HPA, pipeline | — | aws-core:aws-containers, devops-skills:k8s-yaml-generator, devops-skills:helm-generator |
| Lambda | packaging, runtime config, IaC (function, role, event sources, API Gateway/Function URL), env config, pipeline | Dockerfile unless image packaging chosen, Helm | aws-core:aws-serverless, aws-core:aws-iam |
| App Runner | IaC (service, ECR or source config, instance role, VPC connector), pipeline | Helm | aws-core:aws-containers |
| EC2 | IaC (launch template, ASG, ALB, SGs, instance profile), user data, install script, reverse proxy, systemd unit, pipeline | Helm | aws-core:aws-compute, aws-core:aws-networking |

Fargate is a compute option for ECS (and EKS), not a separate platform: record it in `deployment.compute_option`.

Common: least-privilege roles, Secrets Manager references by name, OIDC role assumption for CI, CloudWatch logs, tags from the client profile. aws-core has no Terraform skill; Terraform comes from devops-skills:terraform-generator or the infrastructure specialist.

Validation extras (need E): `terraform plan`, CloudFormation change set creation (creates a change set object: treat as F unless the user says otherwise).
