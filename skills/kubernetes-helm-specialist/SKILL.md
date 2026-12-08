---
name: kubernetes-helm-specialist
description: Generates Kubernetes manifests and Helm charts (Deployment, Service, Ingress/Gateway, ConfigMap, secret references, HPA, PDB, resources, probes, storage, NetworkPolicy, ServiceAccount, per-environment values for dev/qa/staging/prod) for AKS, EKS or GKE. Runs only when the plan's service is Kubernetes-based, the user explicitly asked for manifests, or existing Kubernetes config must be maintained. Never for App Service, Container Apps, Lambda or Cloud Run without a separate Kubernetes requirement.
argument-hint: "[plan path]"
---

# Kubernetes and Helm specialist

## Gate

Proceed only if the plan has `kubernetes.enabled: true` or `helm.enabled: true`. Otherwise stop and tell the caller: "Plan does not use Kubernetes; no manifests generated." This holds even if the repo has a Dockerfile.

## Steps

1. Existing manifests or charts (`existing_deployment_config.kubernetes/helm`)? Update them; keep their layout and naming.
2. Choose output: raw YAML (`deploy/k8s/base` + `overlays/<env>` with Kustomize) or a Helm chart (`charts/<app>/`), per the plan's `helm.enabled`.
3. One Deployment (or StatefulSet only for real state) and Service per deployable service. Start from [references/baseline.md](references/baseline.md):
   - image from the plan's registry, tag set by CI (never `latest`)
   - `resources.requests` and `limits`
   - `readinessProbe` and `livenessProbe` on the health path (add `startupProbe` for slow starters)
   - `securityContext`: `runAsNonRoot`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem` where the app allows, drop all capabilities
   - ServiceAccount with cloud workload identity annotation (AKS: `azure.workload.identity/client-id`; EKS: IRSA role ARN or Pod Identity; GKE: `iam.gke.io/gcp-service-account`)
   - config in ConfigMap; secrets via Secret Store CSI / External Secrets referencing Key Vault, Secrets Manager or Secret Manager — never literal values
   - HPA (CPU and/or custom metric), PDB (`minAvailable: 1` when replicas > 1)
   - Ingress or Gateway for the cloud's controller; TLS from cert-manager or the managed certificate
   - NetworkPolicy: default deny + explicit allows when `network_policies: true`
4. Environments: values files `values-dev.yaml`, `values-qa.yaml`, `values-staging.yaml`, `values-prod.yaml` (replicas, resources, hostnames, autoscaling bounds). Only environments in the plan.
5. External skills, only if approved: `devops-skills:k8s-yaml-generator`, `devops-skills:helm-generator`, validators, or `google-skills:gke-manifest-generation` on GKE.
6. Hand over to validation-specialist (helm lint, helm template per values file, kubeconform, security rules).

## Never

`kubectl apply/create/delete`, `helm install/upgrade` — those are deployment (permission F). Server-side dry-run (`--dry-run=server`) reaches the cluster: permission E.
