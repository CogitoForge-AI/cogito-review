---
title: Quick start
order: 1
---

# Quick start

This quick start focuses on Docker Compose, the fastest path for a first deployment.

For Kubernetes, see [Kubernetes deployment](../deployment/kubernetes.md).

> **Important:** Both Docker and Kubernetes runtime paths are implemented. Choose Docker for local or small self-hosted setups; choose Kubernetes when you already operate a cluster and want Operator-managed agent Jobs.

## Prerequisites

- Docker and Docker Compose
- An OpenAI-compatible LLM endpoint
- A supported Git provider repository
- A public URL for the backend if you want external webhook delivery

## 1. Start the stack

Production deployment does not require cloning the full repository or running `make prod`. Use the production bundle under `deploy/docker/`:

```bash
cd deploy/docker
cp .env.example .env
# Edit .env: secrets, COGITO_REVIEW_FRONTEND_URL, bootstrap admin email

docker compose pull
docker compose up -d
```

If you have cloned the repository for local evaluation, you may instead use `make prod` from the repository root — that target is for a **local prod-like** stack only, not for production servers.

This starts the main application image, worker, PostgreSQL, Redis, and the migration job.

## 2. Open the application

Browse to:

```text
http://localhost:${APP_PORT:-8000}
```

If this is a fresh installation, complete the bootstrap flow and create the initial local administrator account.

## 3. Add an LLM provider

Open **Settings -> LLM Providers** and add an OpenAI-compatible provider profile:

- display name
- logical provider id
- base URL
- API token
- model
- optional explicit OpenCode model name

The platform cannot start review execution until it can resolve a valid enabled provider.

## 4. Add a repository integration

Open **Settings -> Repositories** and register the repository:

- team ownership
- Git provider
- provider credentials
- webhook secret
- optional repository-level LLM override

Exact credential requirements depend on the selected Git provider.

## 5. Configure the repository webhook

Point the provider webhook to the matching backend endpoint under `/api/v1/webhooks/...`.

Example for GitHub:

| Field | Value |
| --- | --- |
| Payload URL | `https://<your-host>/api/v1/webhooks/github` |
| Content type | `application/json` |
| Secret | Match the repository integration secret |
| Events | Pull requests |

Equivalent provider-specific guidance is covered in [Configure Git providers](configure-git-providers.md).

## 6. Trigger a review

Open, reopen, or update a PR or MR that matches the configured repository integration. Cogito Review will:

1. validate the webhook
2. create a review record
3. queue a background job
4. launch an isolated agent container
5. publish findings back to the provider
6. store review results for the web UI

<figure class="figure-shot">
<img src="/images/screenshots/review-findings.png" alt="Review detail page listing findings posted back from an agent run" />
<figcaption>After a successful run, findings appear in the Reviews screen and are published back to the Git provider.</figcaption>
</figure>

## What to verify first

- the webhook is accepted instead of rejected for signature failure
- the review appears in the **Reviews** screen
- the worker can launch the agent container
- findings are posted back to the provider
- the review detail page shows the findings and run metadata

## Next setup steps

- [Configure Git providers](configure-git-providers.md)
- [Configure LLM providers](configure-llm-providers.md)
- [Configure SSO](configure-sso.md)
- [Configure RBAC](configure-rbac.md)
- [Docker deployment details](../deployment/docker.md)
