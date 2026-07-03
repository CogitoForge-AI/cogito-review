---
title: Architecture overview
order: 1
---

# Architecture overview

Cogito Review is an AI-assisted code review system that turns pull request and merge request events into isolated review runs and structured findings.

## Core workflow

1. a Git provider sends a webhook for a PR or MR change
2. the backend validates and records the review request
3. the worker enqueues and dispatches review execution to the configured runtime backend
4. an isolated agent runs (Docker container or Kubernetes Job), prepares the repository workspace
5. the agent runs the review wrapper with the resolved model provider
6. the agent publishes inline and summary comments back to the Git provider
7. the agent reports findings and lifecycle events back to the backend
8. the frontend displays runs, findings, and operational settings

<figure class="figure-shot">
<img src="/images/screenshots/analytics-2.png" alt="Analytics trends dashboard in the web application" />
<figcaption>The web UI surfaces review history, findings, analytics, and administration workflows from the same backend state.</figcaption>
</figure>

## Main components

### Backend

The backend is a FastAPI application responsible for:

- REST API and frontend delivery
- authentication and session handling
- install/bootstrap flows
- webhook validation and normalization
- review persistence
- RBAC enforcement
- agent callback verification

### Frontend

The frontend is a React single-page application responsible for:

- setup and login flows
- team and repository management
- LLM provider, SSO, and RBAC settings
- review list and review detail screens

### Worker

The worker is a Celery process responsible for:

- consuming queued review jobs
- resolving repository and provider configuration
- constructing execution requests
- delegating runtime submission to the selected backend

### Agent

The agent is a one-shot container responsible for:

- preparing the git workspace
- gathering review context
- running the review wrapper
- publishing comments to the Git provider
- posting authenticated callbacks to the backend

## Shared package model

The repository is a workspace monorepo with three Python packages:

- `shared/` for provider protocols, workspace tooling, runtime specs, and callback schemas
- `backend/` for API, services, persistence, auth, RBAC, and worker entrypoints
- `agent/` for review execution orchestration and tooling

This keeps backend and agent behavior aligned without duplicating protocol code.

## Ownership model

The deployment behaves as a single-organization application instance with team-based partitioning.

- teams are the main collaboration and access boundary
- repository integrations belong to teams
- reviews belong to the team that owns the repository integration
- review visibility and retry permissions are enforced at team scope

## Data ownership

### PostgreSQL

Stores durable application state such as:

- reviews and findings
- teams and memberships
- users and organization roles
- repository integrations
- LLM providers
- identity provider configuration
- RBAC catalog and policy data
- audit events

### Redis

Stores operational runtime state such as:

- Celery broker and result data
- session support data

### Workspace storage

Stores ephemeral or semi-persistent git execution state such as:

- repository mirrors
- per-review worktrees

## Architectural boundaries

- The backend is the source of truth for product state.
- The agent does not access the application database directly.
- Runtime backends are execution-focused; repository workspace preparation happens inside the agent.
- Git providers normalize provider-specific behavior while reusing one shared local workspace model.
