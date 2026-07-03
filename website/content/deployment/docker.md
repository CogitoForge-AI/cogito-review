---
title: Docker deployment
order: 1
---

# Docker deployment

Docker Compose is the reference path for non-Kubernetes self-hosting.

For Kubernetes deployments, see [Kubernetes deployment](kubernetes.md).

## Production install

Production hosts do **not** need the full project source checkout. Copy only `deploy/docker/` (or use a release artifact that contains it), configure `.env`, pull images from GHCR, and run:

```bash
docker compose pull
docker compose up -d
```

The repository-root `make prod` target is for contributors testing a prod-like stack locally; it is not the production install command.

## Topology

The reference deployment uses:

- `api`
- `worker`
- `db`
- `redis`
- `migrate` as a one-shot initialization job

The backend and worker share the same main application image. The review agent uses a separate image launched on demand by the worker.

## What each service does

### API

- serves the REST API
- serves the built frontend SPA
- receives Git provider webhooks
- receives authenticated agent callbacks

### Worker

- consumes queued review jobs from Redis
- resolves repository and LLM configuration from PostgreSQL
- submits review execution to the configured runtime backend (Docker or Kubernetes)

### PostgreSQL

- stores reviews, findings, teams, users, LLM providers, repository integrations, RBAC state, identity provider config, and audit data

### Redis

- backs Celery queueing and runtime state
- stores session-related data

### Migration job

- applies forward database migrations before long-running services start

## Runtime requirements (Docker mode)

For Docker-based review execution, the worker needs:

- a writable workspace mounted at `/workspaces`
- access to `/var/run/docker.sock`
- access to the configured agent image

This is how the worker launches one isolated agent container per review.

## Important environment groups

### Application and database

- `DATABASE_URL`
- `APP_PORT`
- database pool sizing settings

### Worker and runtime

- `COGITO_REVIEW_CELERY_BROKER_URL`
- `COGITO_REVIEW_WORKSPACE_ROOT`
- `COGITO_REVIEW_DOCKER_HOST`
- `COGITO_REVIEW_AGENT_IMAGE`
- `COGITO_REVIEW_AGENT_NETWORK`
- `COGITO_REVIEW_AGENT_MEM_LIMIT`
- `COGITO_REVIEW_AGENT_CPUS`

### Callback security

- `COGITO_REVIEW_AGENT_CALLBACK_URL`
- `COGITO_REVIEW_AGENT_CALLBACK_SECRET`

### Authentication and secret handling

- `COGITO_REVIEW_AUTH_ENABLED`
- `COGITO_REVIEW_SESSION_SECRET`
- `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`
- `COGITO_REVIEW_FRONTEND_URL`

## Startup sequence

Typical startup order is:

1. PostgreSQL becomes healthy
2. migrations run
3. Redis becomes healthy
4. API starts
5. worker starts
6. agent containers are spawned only when reviews are queued

## Security notes

- Docker socket access on the worker is privileged and should be treated accordingly.
- Use a dedicated encryption key in production instead of relying on fallback derivation.
- Keep PostgreSQL and Redis isolated and credential-protected.
- Prefer pinned image tags or digests over `latest`.

## What Docker mode means in practice

Docker mode is the default non-Kubernetes review execution model. The worker directly launches the agent container, and the agent does the repository preparation and review work inside its own container lifecycle.
