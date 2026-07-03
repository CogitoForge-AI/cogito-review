# Kubernetes deployment

Deploy Cogito Review on Kubernetes using the manifests in this directory.

The installation includes in-cluster **PostgreSQL** and **Redis** alongside the API, worker, and Operator. Review agents run as one-shot Jobs reconciled by the Cogito Review Operator.

For local kind testing with locally built images, use [`scripts/kind-local-test.sh`](../../scripts/kind-local-test.sh). It uses the same manifests and `deploy.sh` as production.

## Container images

| Component | Image |
|-----------|-------|
| API + worker + migrate | `ghcr.io/cogitoforge-ai/cogito-review:latest` |
| Review agent (Jobs) | `ghcr.io/cogitoforge-ai/cogito-review-agent:latest` |
| Operator | `ghcr.io/cogitoforge-ai/cogito-review-operator:latest` |

Pin a release tag instead of `:latest` in production. Update image references in:

- `02-operator.yaml` — operator image
- `07-configmap.yaml` — `COGITO_REVIEW_AGENT_IMAGE`
- `08-migrate-job.yaml`, `09-api.yaml`, `10-worker.yaml` — app image

## Prerequisites

- Kubernetes 1.28+
- `kubectl` configured for your cluster
- Pull access to `ghcr.io/cogitoforge-ai/*` (public images; use an image pull secret if your cluster requires it)

## Manifest layout

```
deploy/k8s/
├── README.md
├── deploy.sh                  # install script
├── 01-namespace.yaml          # cogito-review + cogito-review-system
├── 02-operator.yaml           # Operator RBAC + Deployment
├── 03-infra-postgres-redis.yaml
├── crd/                       # CustomResourceDefinitions (4 files)
├── 04-secrets.example.yaml    # Template — copy to secrets.yaml
├── 05-app-rbac.yaml           # API / worker / agent ServiceAccounts
├── 06-policies.yaml           # RuntimePolicy + ScalingPolicy CRs
├── 07-configmap.yaml          # Runtime provider and agent settings
├── 08-migrate-job.yaml
├── 09-api.yaml                # API Deployment + Service
└── 10-worker.yaml             # Celery worker Deployment
```

## Quick start

### 1. Prepare secrets

```bash
cp deploy/k8s/04-secrets.example.yaml deploy/k8s/secrets.yaml
```

Edit `deploy/k8s/secrets.yaml` if needed. The example defaults target the in-cluster `postgres` and `redis` Services.

| Secret | Key | Purpose |
|--------|-----|---------|
| `review-db` | `DATABASE_URL` | PostgreSQL connection string |
| `review-redis` | `REDIS_URL` | Redis URL for Celery |
| `review-callback` | `secret` | HMAC secret for agent callbacks |
| `review-session` | `secret` | Session signing secret |
| `review-encryption` | `key` | Encryption key for stored credentials |

Do not commit `secrets.yaml`.

### 2. Deploy

```bash
./deploy/k8s/deploy.sh
```

Or apply manually:

```bash
kubectl apply -f deploy/k8s/01-namespace.yaml
kubectl apply -f deploy/k8s/crd/
kubectl apply -f deploy/k8s/02-operator.yaml
kubectl apply -f deploy/k8s/03-infra-postgres-redis.yaml

kubectl wait --for=condition=available deployment/cogito-review-operator \
  -n cogito-review-system --timeout=180s
kubectl wait --for=condition=ready statefulset/postgres -n cogito-review --timeout=180s
kubectl wait --for=condition=available deployment/redis -n cogito-review --timeout=180s

kubectl apply -f deploy/k8s/secrets.yaml
kubectl apply -f deploy/k8s/07-configmap.yaml
kubectl apply -f deploy/k8s/05-app-rbac.yaml
kubectl apply -f deploy/k8s/06-policies.yaml
kubectl apply -f deploy/k8s/08-migrate-job.yaml

kubectl wait --for=condition=complete job/cogito-review-migrate \
  -n cogito-review --timeout=300s

kubectl apply -f deploy/k8s/09-api.yaml
kubectl apply -f deploy/k8s/10-worker.yaml
```

### 3. Verify

```bash
kubectl get pods -n cogito-review
kubectl get pods -n cogito-review-system
kubectl get cogitoreviewruntimepolicies,cogitoreviewscalingpolicies -n cogito-review
```

Port-forward the API for a smoke test:

```bash
kubectl port-forward -n cogito-review svc/cogito-review-api 8000:8000
curl -s http://localhost:8000/api/v1/health
```

## How review execution works

1. A webhook creates a review row in PostgreSQL.
2. The Celery worker builds a `CogitoReviewRun` CR (Kubernetes mode).
3. The Operator reconciles the CR and creates a one-shot agent Job using `ghcr.io/cogitoforge-ai/cogito-review-agent`.
4. The agent clones the repository inside the Job Pod, runs the review, and sends callbacks to the API.
5. The Operator updates `CogitoReviewRun` status from Job completion.

The worker does **not** mount the Docker socket. Agent workspace is ephemeral (`emptyDir` at `/workspaces`).

## Customization

### Runtime policy

Edit `06-policies.yaml` to change agent Job resources, TTL, timeout, or the agent ServiceAccount.

### Ingress / public URL

These manifests expose the API as a cluster-internal Service only. Add an Ingress or Gateway API resource pointing to `cogito-review-api.cogito-review.svc:8000`, then set `COGITO_REVIEW_FRONTEND_URL` in `07-configmap.yaml` if needed.

## Upgrades

1. Update image tags in the manifest files listed above.
2. Re-apply changed manifests:

```bash
kubectl apply -f deploy/k8s/02-operator.yaml
kubectl apply -f deploy/k8s/09-api.yaml
kubectl apply -f deploy/k8s/10-worker.yaml
```

3. Run migrations when the app version requires it:

```bash
kubectl delete job cogito-review-migrate -n cogito-review --ignore-not-found
kubectl apply -f deploy/k8s/08-migrate-job.yaml
kubectl wait --for=condition=complete job/cogito-review-migrate -n cogito-review --timeout=300s
```

## CRD sync

CRD YAML under `deploy/k8s/crd/` is copied from `operator/config/crd/bases/`. After changing Go API types, regenerate and copy:

```bash
cd operator && make manifests
cp config/crd/bases/*.yaml ../deploy/k8s/crd/
```

## Uninstall

```bash
kubectl delete -f deploy/k8s/10-worker.yaml --ignore-not-found
kubectl delete -f deploy/k8s/09-api.yaml --ignore-not-found
kubectl delete -f deploy/k8s/08-migrate-job.yaml --ignore-not-found
kubectl delete -f deploy/k8s/06-policies.yaml --ignore-not-found
kubectl delete -f deploy/k8s/05-app-rbac.yaml --ignore-not-found
kubectl delete -f deploy/k8s/07-configmap.yaml --ignore-not-found
kubectl delete -f deploy/k8s/secrets.yaml --ignore-not-found
kubectl delete -f deploy/k8s/03-infra-postgres-redis.yaml --ignore-not-found
kubectl delete -f deploy/k8s/02-operator.yaml --ignore-not-found
kubectl delete -f deploy/k8s/crd/ --ignore-not-found
kubectl delete -f deploy/k8s/01-namespace.yaml --ignore-not-found
```

Deleting CRDs removes all custom resources in the cluster.

## Local development (kind)

```bash
./scripts/kind-local-test.sh
```

This builds local images and deploys via Helm (`deploy/helm/`).

## Helm chart

An equivalent Helm chart is available under [`deploy/helm/`](../helm/). Prefer Helm for installs and upgrades:

```bash
cp deploy/helm/values-secrets.example.yaml deploy/helm/values-secrets.yaml
./deploy/helm/deploy.sh
```

See [`deploy/helm/README.md`](../helm/README.md).
