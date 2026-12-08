# Resource patterns by service

Minimum resource sets. Names and tags come from the client profile.

## Azure (Terraform azurerm ~> 3.100 or 4.x — match what the repo uses)

azurerm 4.x needs `subscription_id` in the provider block (or `ARM_SUBSCRIPTION_ID`); use a variable, never a literal. Prefer the 4.x argument names (`rbac_authorization_enabled`, `enabled_metric`) — the old ones validate with deprecation warnings.

Key Vault secret names allow letters, digits and dashes only: map env var names (`DATABASE_URL`) to `DATABASE-URL` in a variable and reference by that name; `validate_plan.py` lists the mapping under `derived`. Key Vault names are 3–24 chars: use the client's `naming.env_codes` / `region_codes` (e.g. `staging` → `stg`).

Private registry (ACR/ECR/Artifact Registry with private endpoint, as most client policies want) is unreachable from GitHub-hosted runners: say so, and pair it with self-hosted runners in the VNet (see cicd-specialist) or an explicitly approved public-access exception for non-prod. First deploy order: registry → push first image → apps.

**Container Apps**: `azurerm_resource_group`, `azurerm_log_analytics_workspace`, `azurerm_container_registry` (admin disabled), `azurerm_user_assigned_identity`, `azurerm_role_assignment` (AcrPull on the registry for the identity), `azurerm_container_app_environment` (VNet `infrastructure_subnet_id` when private), `azurerm_container_app` (identity, `registry { identity = ... }`, `ingress { external_enabled, target_port }`, `template { min_replicas, max_replicas, http_scale_rule or custom_scale_rule }`, secrets as `key_vault_secret_id` + identity). Jobs: `azurerm_container_app_job` for scheduled/event work.

**App Service**: `azurerm_service_plan` (os_type Linux, sku from traffic), `azurerm_linux_web_app` (`site_config.application_stack` node/python/java/dotnet, `always_on`, `health_check_path`, identity, app settings with `@Microsoft.KeyVault(SecretUri=...)` references), `azurerm_linux_web_app_slot` for staging, `azurerm_application_insights`.

**Functions**: storage account, `azurerm_service_plan` (FC1 Flex Consumption or EP1), `azurerm_linux_function_app` (or flex resource where provider supports it), identity, App Insights, Key Vault references.

**AKS**: `azurerm_kubernetes_cluster` (system node pool, `oidc_issuer_enabled`, `workload_identity_enabled`, network plugin azure overlay, `key_vault_secrets_provider`), user node pool, ACR + AcrPull for kubelet identity, Log Analytics, optional private cluster.

**VMs**: VNet/subnet, NSG (only required ports), `azurerm_linux_virtual_machine` or VMSS with `custom_data` (cloud-init), managed identity, Bastion instead of public SSH, Azure Monitor agent.

## AWS (Terraform aws ~> 5.x, or CloudFormation)

**ECS on Fargate**: `aws_ecr_repository` (scan on push, immutable tags), `aws_ecs_cluster`, `aws_cloudwatch_log_group`, `aws_iam_role` (execution role with ECR/logs/secrets read; task role least privilege), `aws_ecs_task_definition` (`requires_compatibilities = ["FARGATE"]`, `network_mode = "awsvpc"`, secrets from Secrets Manager ARNs), `aws_ecs_service` (private subnets, `deployment_circuit_breaker { enable = true, rollback = true }`), ALB + target group + listener (HTTPS with ACM), security groups, `aws_appautoscaling_target/policy`.

**EKS**: VPC (or existing), `aws_eks_cluster`, managed node group or Fargate profile or Auto Mode, OIDC provider / Pod Identity, ECR, AWS Load Balancer Controller via Helm values (installed later by the user), CloudWatch Container Insights.

**Lambda**: `aws_iam_role` (basic execution + only needed actions), `aws_lambda_function` (zip from CI artifact or image), `aws_lambda_event_source_mapping` (SQS/Kinesis) or EventBridge rule / S3 notification, `aws_lambda_function_url` or API Gateway HTTP API, log group with retention.

**App Runner**: `aws_apprunner_service` (image from ECR with access role, or source), instance role, VPC connector for private resources, auto scaling configuration.

**EC2**: launch template (`user_data`), Auto Scaling group across private subnets, ALB, SGs, instance profile with SSM managed policy (no SSH key), CloudWatch agent.

## GCP (Terraform google ~> 5.x/6.x)

**Cloud Run**: `google_artifact_registry_repository` (DOCKER), `google_service_account`, `google_cloud_run_v2_service` (`template.service_account`, `containers.env.value_source.secret_key_ref`, `scaling`, ingress), `google_cloud_run_v2_service_iam_member` (invoker: `allUsers` only for public apps), `google_secret_manager_secret` (+ accessor binding). Jobs: `google_cloud_run_v2_job` + Cloud Scheduler.

**Cloud Functions (2nd gen / Cloud Run functions)**: source bucket + object, `google_cloudfunctions2_function` (`build_config.runtime`, `entry_point`, `service_config.service_account_email`, `event_trigger` with Eventarc type and Pub/Sub topic or bucket), service account with only the needed roles.

**GKE**: `google_container_cluster` (Autopilot `enable_autopilot = true` unless node control is needed; private nodes; Workload Identity), Artifact Registry, service accounts.

**App Engine**: `app.yaml` (runtime, instance class, scaling, env vars without secrets), `google_app_engine_application` only if the project has none.

**Compute Engine**: instance template (startup script, service account, no external IP), regional MIG + autoscaler, health check, HTTPS load balancer, firewall rules for LB ranges only, IAP for admin access.
