---
title: Home
nav_title: Overview
---

# Cogito Review

Cogito Review is a self-hosted AI-assisted code review platform for pull requests and merge requests. It listens to repository events, runs an isolated review agent, publishes structured feedback back to the Git provider, and keeps review history in a web application.

The platform is built as a monorepo with a FastAPI backend, Celery worker, React frontend, and one-shot agent containers for review execution. PostgreSQL stores durable application state; Redis backs queueing and session support.

This documentation site is built with [Cogito Publish](https://publish.cogito-ai.org/).

> **Warning:** Cogito Review is pre-1.0 and still under active development. Docker Compose is the fastest path for local setup. Kubernetes is also supported for cluster deployments via `deploy/k8s/`.

## Where to start

This documentation follows the [Diátaxis](https://diataxis.fr/) framework, which splits docs into four kinds, each serving a different need:

- **Getting started** — learning-oriented. Start here if you are new: deploy the stack, configure providers, and trigger your first review.
- **Configuration guides** — task-oriented recipes for specific setup problems (Git providers, LLM endpoints, SSO, RBAC).
- **Deployment** — how to run Cogito Review with Docker Compose or Kubernetes.
- **Architecture** — understanding-oriented discussion of components, runtime boundaries, and data ownership.
- **Security and operations** — authentication boundaries, secret handling, metrics, and operational guidance.
- **Reference** — precise descriptions of what is implemented today versus what is still forward-looking.

## Feature highlights

<div class="shot-grid">
<figure class="figure-shot">
<img src="/images/screenshots/review-findings.png" alt="Review detail page with structured findings" />
<figcaption>Review detail: structured findings with severity, file location, and descriptions.</figcaption>
</figure>
<figure class="figure-shot">
<img src="/images/screenshots/analytics-1.png" alt="Analytics overview dashboard" />
<figcaption>Analytics overview for review activity and repository coverage.</figcaption>
</figure>
</div>

- **Automated PR/MR reviews** — review runs are triggered when a pull request or merge request is opened, updated, or retried.
- **Structured findings** — each finding includes severity, file location, title, and description.
- **Multi-provider Git support** — GitHub, GitLab, Azure DevOps, Bitbucket Cloud, and Bitbucket Data Center.
- **OpenAI-compatible LLM profiles** — reusable endpoint configuration with organization defaults and repository-level overrides.
- **Isolated agent execution** — reviews run in one-shot containers instead of inside the API process.
- **Team-scoped RBAC** — action-based permissions with organization and team roles.
- **Optional SSO** — OIDC and SAML 2.0 for browser users, alongside local bootstrap login.
- **Self-hosted by design** — application state, permissions, and configuration stay in your deployment.

## Platform components

- The **backend** stores product state, serves the API, handles authentication, receives webhooks, and verifies agent callbacks.
- The **worker** turns queued reviews into execution requests and submits them to the active runtime backend.
- The **agent** prepares the repository workspace, runs the review wrapper, publishes comments, and reports results back to the backend.
- The **frontend** exposes setup, settings, review history, findings, and administration workflows.

## Requirements

- Docker and Docker Compose for the Docker deployment path, or Kubernetes 1.28+ for the cluster path
- An OpenAI-compatible LLM endpoint
- A supported Git provider repository
- A public URL for the backend if you want external webhook delivery

## Quick links

| Goal | Start here |
| --- | --- |
| Deploy with Docker Compose | [Quick start](getting-started/quick-start.md) |
| Deploy on Kubernetes | [Kubernetes deployment](deployment/kubernetes.md) |
| Connect a repository | [Configure Git providers](getting-started/configure-git-providers.md) |
| Add a model endpoint | [Configure LLM providers](getting-started/configure-llm-providers.md) |
| Understand the system | [Architecture overview](architecture/overview.md) |
| Check implementation status | [Support matrix](reference/support-matrix.md) |
