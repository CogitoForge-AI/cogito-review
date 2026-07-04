# Deployment

## Production vs repository checkout

Production deployment does **not** require cloning this repository or running `make prod`.

- **Production (Docker Compose):** copy only the files under [`deploy/docker/`](../deploy/docker/) to your host (or fetch that directory from a release artifact). Pull pre-built images from GHCR and start the stack with `docker compose` — see [`deploy/docker/README.md`](../deploy/docker/README.md).
- **Production (Kubernetes):** install with Helm from [`deploy/helm/`](../deploy/helm/) or apply manifests from [`deploy/k8s/`](../deploy/k8s/) — see [`deploy/helm/README.md`](../deploy/helm/README.md) and [`deploy/k8s/README.md`](../deploy/k8s/README.md).
- **`make prod` (repository root):** contributor convenience for a **local prod-like** stack when you already have the full monorepo checked out. It is not the production install path.

The root [`docker-compose.yaml`](../docker-compose.yaml) documents deployment topology for developers; [`deploy/docker/docker-compose.yaml`](../deploy/docker/docker-compose.yaml) is the production-oriented Compose bundle.

## Supported deployment paths

Cogito Review supports two production deployment paths:

- **Docker mode** — Docker Compose for local development, simple self-hosting, and environments without Kubernetes
- **Kubernetes mode** — manifests under `deploy/k8s/` with Operator-managed review execution

Both paths share the same application images and agent callback model. The difference is how the worker submits review execution: Docker launches one-shot agent containers directly; Kubernetes creates `CogitoReviewRun` custom resources that the Operator reconciles into agent Jobs.

For Kubernetes installation steps, see [`deploy/k8s/README.md`](../deploy/k8s/README.md).

## Docker Compose deployment

Docker Compose is the reference path for local development and non-Kubernetes environments.

Main services:

- `api`
- `worker`
- `db`
- `redis`
- `migrate` as a one-shot init job

The backend and worker use the same main application image. The review agent uses a separate image that the worker launches on demand.

## Images

Current images:

- main app image: `ghcr.io/cogitoforge-ai/cogito-review`
- agent image: `ghcr.io/cogitoforge-ai/cogito-review-agent`

The main image bundles:

- backend API
- built frontend SPA
- runtime dependencies for auth and migrations

## Compose topology

The reference deployment topology is defined in `docker-compose.yaml`.

### API service

Responsibilities:

- serve REST API
- serve frontend static assets
- receive webhooks
- receive agent callbacks

### Worker service

Responsibilities (Docker mode):

- consume Celery review jobs
- mount the shared workspace volume
- access the Docker socket
- spawn one-shot agent containers

### Database and Redis

- PostgreSQL stores relational state
- Redis stores session and Celery runtime state

### Migration service

`migrate` runs `dbmate` before the long-running services start.

## Workspace and socket requirements (Docker mode)

The Docker runtime requires the worker to have:

- a writable workspace volume mounted at `/workspaces`
- access to `/var/run/docker.sock`

This is necessary because the worker launches one agent container per review.

In Kubernetes mode the worker does not use the Docker socket. Agent workspace is ephemeral inside each Job Pod.

## Environment configuration

Configuration is split into **infrastructure env** (set at deploy time, not editable in the UI) and **system settings** (stored in PostgreSQL, editable by org admins under **Settings → System**).

### Infrastructure env (deploy time)

#### Application and database

- `DATABASE_URL`
- `APP_PORT`
- pool sizing settings

#### Worker and runtime

Shared:

- `COGITO_REVIEW_RUNTIME_PROVIDER` (`docker` or `k8s`)
- `COGITO_REVIEW_CELERY_BROKER_URL`
- `COGITO_REVIEW_WORKSPACE_ROOT`

Docker-only:

- `COGITO_REVIEW_DOCKER_HOST`
- `COGITO_REVIEW_AGENT_NETWORK`

Kubernetes-only:

- `COGITO_REVIEW_K8S_RUN_NAMESPACE`
- `COGITO_REVIEW_K8S_RUNTIME_POLICY_REF`
- `COGITO_REVIEW_K8S_SCALING_POLICY_REF`
- `COGITO_REVIEW_K8S_KUBECONFIG_PATH` (optional)

#### Agent callback security

- `COGITO_REVIEW_AGENT_CALLBACK_URL`
- `COGITO_REVIEW_AGENT_CALLBACK_SECRET`

#### Auth bootstrap and secrets

- `COGITO_REVIEW_AUTH_ENABLED`
- `COGITO_REVIEW_SESSION_SECRET`
- `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`
- `COGITO_REVIEW_BOOTSTRAP_ORG_ADMIN_EMAIL`

#### Observability

- `COGITO_REVIEW_METRICS_ENABLED`
- `COGITO_REVIEW_METRICS_BIND_HOST`
- `COGITO_REVIEW_METRICS_BIND_PORT`

### System settings (database, UI)

Org admins configure these via **Settings → System** after install. They are **not** read from env. Migration `028_organization_system_settings.sql` seeds defaults for the default organization.

| Group | Examples |
| --- | --- |
| General | `frontend_url`, `public_api_url`, `session_ttl_seconds`, organization name |
| Review | `review_timeout_seconds`, `opencode_agent`, `default_system_prompt` |
| Analytics | rolling/backfill windows, rollup intervals |
| Runtime limits | `agent_image`, `agent_mem_limit`, `agent_cpus`, `worker_concurrency` |
| Application | `cors_origins`, `recent_review_limit` |
| GitHub App | App ID, slug, private key, webhook secret (encrypted in DB) |

Some fields require a service restart after save (`cors_origins`, `worker_concurrency`). Review runtime fields apply on the next job when the worker reads from the database.

### GitHub.com (two options)

GitHub.com supports **two team connection methods** — a team may use one or both:

| Method | `auth_type` | When to use |
| --- | --- | --- |
| **GitHub App** | `app` | Recommended for orgs; configure under **Settings → System → GitHub App** |
| **Personal access token** | `pat` | Simple setup; no GitHub App required; webhook secret per repository |

**GitHub App** credentials (App method only) are stored encrypted in `organization_github_app`, not in env.

Setup URL (GitHub App settings): `{backend}/api/v1/github/app/callback`
Webhook URL: `{backend}/api/v1/webhooks/github/app`

**Full step-by-step guide (create App, permissions, events, troubleshooting):** `website/content/deployment/github-app-setup.md`

## GitHub App credentials

GitHub App private keys are stored **encrypted in PostgreSQL** (`organization_github_app`), not in deployment env vars.

**Purpose:** the backend signs short-lived App JWTs (RS256, ~9 minutes) with this key. Those JWTs authenticate Cogito Review as the GitHub App when calling:

- `POST /app/installations/{installation_id}/access_tokens` (runtime review tokens)
- `GET /app/installations/{id}` (metadata after install callback)
- `GET /installation/repositories` (repo picker; via installation token)

This is separate from **installation access tokens** (minted at runtime, ~1 hour TTL) and from the **webhook secret** (inbound webhook verification).

**How to configure:**

1. Create the GitHub App (see `website/content/deployment/github-app-setup.md`).
2. As org admin, open **Settings → System → GitHub App** and enter App ID, slug, private key, and webhook secret.

Do not commit `.pem` files. To rotate: generate a new key in GitHub App settings, update via System settings, then rolling-restart API and worker processes if needed.

See also: `website/content/deployment/github-app-setup.md`.

### Main application image

The root `Dockerfile` is multi-stage:

1. build frontend with Vite
2. install Python workspace dependencies with `uv`
3. assemble runtime image with backend code and built SPA

### Agent image

`agent/Dockerfile` builds a separate runtime containing:

- OpenCode binary
- Python review runner
- git and SSH tools
- bundled review skill

## Kubernetes deployment

Kubernetes mode deploys the API, worker, and Operator into a cluster. Review agents run as one-shot Jobs reconciled from `CogitoReviewRun` resources.

Main components:

- `cogito-review` namespace — API, worker, migration job, runtime policy CRs
- `cogito-review-system` namespace — Operator deployment
- PostgreSQL and Redis deployed in-cluster via `03-infra-postgres-redis.yaml`

The worker is configured with `COGITO_REVIEW_RUNTIME_PROVIDER=k8s`. It does not mount the Docker socket. Instead it creates per-review Secrets and submits `CogitoReviewRun` CRs; the Operator creates the agent Job.

Important Kubernetes-specific settings:

- `COGITO_REVIEW_RUNTIME_PROVIDER=k8s`
- `COGITO_REVIEW_K8S_RUN_NAMESPACE`
- `COGITO_REVIEW_K8S_RUNTIME_POLICY_REF`
- `COGITO_REVIEW_K8S_SCALING_POLICY_REF`
- `COGITO_REVIEW_K8S_KUBECONFIG_PATH` (optional; in-cluster config is used when empty inside the cluster)
- `COGITO_REVIEW_AGENT_IMAGE`
- `COGITO_REVIEW_AGENT_CALLBACK_URL`

See [`deploy/k8s/README.md`](../deploy/k8s/README.md) for manifest layout, secrets, apply order, and upgrade steps.

## Runtime support matrix

### Implemented

- Docker runtime provider
- Docker Compose deployment topology
- Kubernetes runtime provider (`K8sRuntimeProvider`)
- Kubernetes manifests, CRDs, and Operator
- Operator reconciliation of `CogitoReviewRun` into agent Jobs

### Not explicitly implemented

- Podman Compose repository tooling

## Podman status

Podman Compose is not explicitly supported in repository tooling. Docker mode remains the non-Kubernetes path.

## Security-sensitive deployment notes

- treat Docker socket access on the worker as privileged (Docker mode only)
- use a strong callback secret for agent-to-backend communication
- use a dedicated encryption key for stored secrets in production
- prefer pinned image tags or digests instead of `latest`
- protect PostgreSQL and Redis with network isolation and credentials
- ensure the public `frontend_url` is set correctly for OIDC and SAML redirect generation

## Operational startup sequence

Typical startup order:

1. PostgreSQL becomes healthy
2. migrations run
3. Redis becomes healthy
4. API starts
5. worker starts
6. review agents run only when reviews are queued (Docker containers or Kubernetes Jobs)

## Development deployment

Local development uses `docker-compose.override.yaml` in addition to the base compose file to enable:

- frontend HMR
- backend reload
- compose watch behavior
- local agent image builds

This is a developer workflow, not the production topology.

## Observability

For Prometheus scrape endpoints, metric names, and configuration, see [`observability.md`](observability.md).
