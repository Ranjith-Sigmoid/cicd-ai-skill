# GCP deployment workflow

| Service | Generate | Do not generate | External skills (with consent) |
|---|---|---|---|
| Cloud Run | Dockerfile, Artifact Registry repo, Cloud Run service (Terraform `google_cloud_run_v2_service`), service account + IAM, Secret Manager refs, pipeline | Helm, Kubernetes YAML | google-skills:cloud-run-basics, google-skills:google-cicd-terraform |
| Cloud Functions | function source layout, `requirements.txt`/`package.json`, trigger (Eventarc/Pub/Sub/Storage), IaC, service account, pipeline | Dockerfile, Helm | google-skills:gcloud |
| GKE | IaC (Autopilot or Standard), Artifact Registry, Workload Identity, Dockerfile, manifests or Helm, Gateway/Ingress, HPA, pipeline | — | google-skills:gke-basics, google-skills:gke-manifest-generation, devops-skills:helm-generator |
| App Engine | `app.yaml`, IaC where useful, pipeline | Helm | google-skills:gcloud |
| Compute Engine | IaC (instance template, MIG, firewall, LB), startup script, install script, reverse proxy, systemd unit, pipeline | Helm | google-skills:compute-vm-creation |

Google's GKE/Cloud Run skills install with `npx skills add google/skills` (permission C), not `/plugin`. No skill exists for App Engine, Cloud Functions or Artifact Registry; the infrastructure specialist covers them.

Common: one service account per workload, Secret Manager, Workload Identity Federation for CI (no JSON keys), labels from the client profile.
