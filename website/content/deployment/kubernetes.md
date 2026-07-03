---
title: Kubernetes deployment
order: 2
---

# Kubernetes deployment

Kubernetes is a supported deployment path alongside Docker Compose. The reference manifests install PostgreSQL, Redis, the API, worker, and Operator in-cluster. Review agents run as one-shot Jobs reconciled from `CogitoReviewRun` custom resources.

## Container images

| Component | Image |
| --- | --- |
| API, worker, migrate | `ghcr.io/cogitoforge-ai/cogito-review` |
| Review agent (Jobs) | `ghcr.io/cogitoforge-ai/cogito-review-agent` |
| Operator | `ghcr.io/cogitoforge-ai/cogito-review-operator` |

Pin a release tag instead of `:latest` in production.

## Prerequisites

- Kubernetes 1.28+
- `kubectl` configured for your cluster
- pull access to `ghcr.io/cogitoforge-ai/*`

## Manifest layout

The manifests live under `deploy/k8s/`:

- `01-namespace.yaml` — `cogito-review` and `cogito-review-system` namespaces
- `02-operator.yaml` — Operator RBAC and Deployment
- `03-infra-postgres-redis.yaml` — in-cluster PostgreSQL and Redis
- `crd/` — CustomResourceDefinitions
- `04-secrets.example.yaml` — template for required secrets
- `05-app-rbac.yaml` — ServiceAccounts for API, worker, and agent Jobs
- `06-policies.yaml` — `CogitoReviewRuntimePolicy` and `CogitoReviewScalingPolicy`
- `07-configmap.yaml` — runtime provider and agent settings
- `08-migrate-job.yaml` — database migration job
- `09-api.yaml` — API Deployment and Service
- `10-worker.yaml` — Celery worker Deployment
- `deploy.sh` — install script

Full install and upgrade commands are documented in [`deploy/k8s/README.md`](https://github.com/CogitoForge-AI/cogito-review/blob/main/deploy/k8s/README.md).

## Quick start

### 1. Prepare secrets

```bash
cp deploy/k8s/04-secrets.example.yaml deploy/k8s/secrets.yaml
```

Edit `deploy/k8s/secrets.yaml` if needed. The example defaults target the in-cluster `postgres` and `redis` Services.

Do not commit `secrets.yaml`.

### 2. Deploy

```bash
./deploy/k8s/deploy.sh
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
2. The Celery worker builds a `CogitoReviewRun` CR and per-review Secrets.
3. The Operator reconciles the CR and creates a one-shot agent Job.
4. The agent clones the repository inside the Job Pod, runs the review, and sends callbacks to the API.
5. The Operator updates `CogitoReviewRun` status from Job completion.

The worker does **not** mount the Docker socket. Agent workspace is ephemeral (`emptyDir` at `/workspaces`).

## Important environment settings

The reference ConfigMap sets:

- `COGITO_REVIEW_RUNTIME_PROVIDER=k8s`
- `COGITO_REVIEW_K8S_RUN_NAMESPACE=cogito-review`
- `COGITO_REVIEW_AGENT_IMAGE`
- `COGITO_REVIEW_AGENT_CALLBACK_URL` pointing at the in-cluster API Service

Runtime policy CRs in `06-policies.yaml` control agent Job resources, TTL, timeout, and the agent ServiceAccount.

## Ingress and public URL

The reference manifests expose the API as a cluster-internal Service only. Add an Ingress or Gateway API resource pointing to `cogito-review-api.cogito-review.svc:8000`, then set `COGITO_REVIEW_FRONTEND_URL` in the ConfigMap when browser users need the correct redirect URLs.

## Local development (kind)

```bash
./scripts/kind-local-test.sh
```

This builds local images, loads them into kind, and runs the same `deploy/k8s/deploy.sh` script used for cluster installs.

## When to choose Kubernetes

Choose Kubernetes when you want:

- cluster-native review execution without Docker socket access on workers
- Operator-managed agent Jobs and runtime policy CRs
- a self-contained cluster install including PostgreSQL and Redis

Choose Docker Compose when you want the fastest local or small self-hosted setup without a cluster.
