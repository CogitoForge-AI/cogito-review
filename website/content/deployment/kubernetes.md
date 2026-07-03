---
title: Kubernetes deployment
order: 2
---

# Kubernetes deployment

Kubernetes is a supported production deployment path alongside Docker Compose. Review agents run as one-shot Jobs reconciled by the Cogito Review Operator from `CogitoReviewRun` custom resources.

> **Note:** The reference manifests under `deploy/k8s/` use explicit Deployments for API and worker. An alternative GitOps-style path uses a `CogitoReviewInstallation` CR and lets the Operator manage lifecycle.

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
- external PostgreSQL reachable from the cluster
- external Redis reachable from the cluster (Celery broker)
- pull access to `ghcr.io/cogitoforge-ai/*`

## Manifest layout

The manifests live under `deploy/k8s/`:

- `01-namespace.yaml` — `cogito-review` and `cogito-review-system` namespaces
- `02-operator.yaml` — Operator RBAC and Deployment
- `crd/` — CustomResourceDefinitions
- `04-secrets.example.yaml` — template for required secrets
- `05-configmap.yaml` — runtime provider and agent settings
- `06-app-rbac.yaml` — ServiceAccounts for API, worker, and agent Jobs
- `07-policies.yaml` — `CogitoReviewRuntimePolicy` and `CogitoReviewScalingPolicy`
- `08-migrate-job.yaml` — database migration job
- `09-api.yaml` — API Deployment and Service
- `10-worker.yaml` — Celery worker Deployment

Full install and upgrade commands are documented in [`deploy/k8s/README.md`](https://github.com/CogitoForge-AI/cogito-review/blob/main/deploy/k8s/README.md).

## Quick start

### 1. Prepare secrets

```bash
cp deploy/k8s/04-secrets.example.yaml deploy/k8s/secrets.yaml
```

Edit `deploy/k8s/secrets.yaml` with:

- PostgreSQL `DATABASE_URL`
- Redis `REDIS_URL` for Celery
- agent callback HMAC secret
- session signing secret
- encryption key for stored credentials

Do not commit `secrets.yaml`.

### 2. Install platform components

```bash
kubectl apply -f deploy/k8s/01-namespace.yaml
kubectl apply -f deploy/k8s/crd/
kubectl apply -f deploy/k8s/02-operator.yaml

kubectl wait --for=condition=available deployment/cogito-review-operator \
  -n cogito-review-system --timeout=120s
```

### 3. Install application

```bash
kubectl apply -f deploy/k8s/secrets.yaml
kubectl apply -f deploy/k8s/05-configmap.yaml
kubectl apply -f deploy/k8s/06-app-rbac.yaml
kubectl apply -f deploy/k8s/07-policies.yaml
kubectl apply -f deploy/k8s/08-migrate-job.yaml

kubectl wait --for=condition=complete job/cogito-review-migrate \
  -n cogito-review --timeout=300s

kubectl apply -f deploy/k8s/09-api.yaml
kubectl apply -f deploy/k8s/10-worker.yaml
```

### 4. Verify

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

Runtime policy CRs in `07-policies.yaml` control agent Job resources, TTL, timeout, and the agent ServiceAccount.

## Ingress and public URL

The reference manifests expose the API as a cluster-internal Service only. Add an Ingress or Gateway API resource pointing to `cogito-review-api.cogito-review.svc:8000`, then set `COGITO_REVIEW_FRONTEND_URL` in the ConfigMap when browser users need the correct redirect URLs.

## When to choose Kubernetes

Choose Kubernetes when you want:

- cluster-native review execution without Docker socket access on workers
- Operator-managed agent Jobs and runtime policy CRs
- GitOps-friendly installation and upgrade workflows

Choose Docker Compose when you want the fastest local or small self-hosted setup without a cluster.
