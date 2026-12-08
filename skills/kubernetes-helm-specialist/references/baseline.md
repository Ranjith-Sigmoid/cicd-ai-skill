# Baseline workload

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders
  labels: {app.kubernetes.io/name: orders}
spec:
  replicas: 2
  selector:
    matchLabels: {app.kubernetes.io/name: orders}
  template:
    metadata:
      labels: {app.kubernetes.io/name: orders}
    spec:
      serviceAccountName: orders
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: orders
          image: REGISTRY/orders:TAG
          ports: [{containerPort: 8000}]
          envFrom:
            - configMapRef: {name: orders-config}
          env:
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef: {name: orders-secrets, key: DATABASE_URL}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {cpu: 500m, memory: 256Mi}
          readinessProbe:
            httpGet: {path: /healthz, port: 8000}
            periodSeconds: 10
          livenessProbe:
            httpGet: {path: /healthz, port: 8000}
            initialDelaySeconds: 15
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: {name: orders}
spec:
  scaleTargetRef: {apiVersion: apps/v1, kind: Deployment, name: orders}
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource: {name: cpu, target: {type: Utilization, averageUtilization: 70}}
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: {name: orders}
spec:
  minAvailable: 1
  selector:
    matchLabels: {app.kubernetes.io/name: orders}
```

`orders-secrets` is created by the Secret Store CSI driver or External Secrets from the cloud secret store, not committed.

Ingress classes: AKS application routing (`webapprouting.kubernetes.azure.com`) or AGIC; EKS AWS Load Balancer Controller (`alb`); GKE Gateway API (`gke-l7-global-external-managed`).
