# Architecture Overview

## System purpose

Cogito Review is an AI-assisted code review platform that listens to pull request or merge request events, runs an isolated coding-agent review, stores the results, and exposes them in a web application.

The system is built around one core workflow:

1. a Git provider sends a webhook for a PR or MR change
2. the backend validates and records a review request
3. the worker submits review execution to the configured runtime backend
4. an isolated review agent runs (Docker container or Kubernetes Job)
5. the agent analyzes the code through a selected runtime wrapper and posts comments back to the Git provider
6. the agent reports findings to the backend
7. the frontend displays runs, findings, and operational settings

## Main components

### Backend

The backend is a FastAPI application responsible for:

- serving the REST API
- serving the built frontend SPA
- handling install and authentication flows
- storing and querying application state in PostgreSQL
- validating inbound webhooks
- receiving callback events from the review agent
- enforcing RBAC permissions

### Frontend

The frontend is a React single-page application responsible for:

- install and login flows
- team and repository management
- LLM provider configuration
- SSO and RBAC settings
- review list and review detail screens

### Worker

The worker is a Celery process that:

- consumes queued review jobs from Redis
- resolves review runtime configuration from PostgreSQL
- starts the isolated review agent through the runtime provider

### Agent executor

The agent executor is a separate one-shot container that:

- prepares the repository workspace
- assembles review context and selects a shared coding-agent wrapper
- runs the wrapper to produce normalized findings
- posts inline and summary comments to the Git provider
- sends lifecycle callbacks and findings to the backend

## Shared packages

The repository is a workspace monorepo with three Python packages:

- `shared/`: provider protocols, review agent abstractions, git and CI providers, workspace tooling, runtime specs, callback schema
- `backend/`: API, services, persistence, auth, RBAC, worker entrypoints
- `agent/`: review runner, review reporting, MCP server, container runtime entrypoints

This allows backend and agent to share protocols and provider logic without duplicating implementation.

## Current high-level flow

```text
Git webhook
  -> FastAPI webhook endpoint
  -> Review row in PostgreSQL
  -> Celery task in Redis
  -> Worker resolves repo + LLM config
  -> Runtime submits execution (Docker container or CogitoReviewRun -> Job)
  -> Agent prepares git worktree and CI summary
  -> Agent selects shared runtime wrapper
  -> Wrapper review run returns findings
  -> Inline comments + summary comment posted to provider
  -> Callback event to backend
  -> Findings persisted in PostgreSQL
  -> Frontend reads review state and findings
```

## Integration boundaries

### Git providers

Current Git provider support:

- GitHub
- GitLab
- Azure DevOps
- Bitbucket Cloud
- Bitbucket Data Center

Each provider is responsible for:

- webhook validation
- webhook payload parsing
- PR or MR metadata retrieval
- repository clone access
- PR or MR comment publishing
- blob URL generation for findings

### CI providers

CI context is optional and provider-specific.

Current CI support:

- GitHub Actions
- GitLab CI
- Bitbucket Cloud pipelines
- Bitbucket Data Center builds
- no-op fallback for providers without CI integration in this codebase

### Identity providers

Current authentication integration support:

- OIDC
- SAML 2.0
- local bootstrap login

### LLM providers

LLM configuration is stored in PostgreSQL and materialized into OpenCode-compatible provider configuration at runtime.

The current model is “OpenAI-compatible endpoint profiles” rather than hard-coded vendor SDK integrations.

Review execution itself is a separate concern.
The shared agent contract, runtime factory, runtime models, and the current
`OpenCodeAgent` implementation live in `shared/coreview_shared/agent/`.
Today only the `opencode` runtime kind is enabled end to end.

## Data ownership

### PostgreSQL

Primary persistent state:

- reviews and review findings
- teams and memberships
- users and organization roles
- repository integrations
- LLM providers
- identity provider configuration
- RBAC catalog and permission matrix
- audit events

### Redis

Ephemeral operational state:

- Celery broker and backend
- browser session records
- auth/session support data

### Workspace volume

Ephemeral or semi-persistent git workspace state:

- repository mirrors
- per-review worktrees

## Architectural characteristics

- API and frontend are deployed together in one main application image
- worker runs separately but shares the same Python application codebase
- agent execution is isolated in a dedicated image
- backend is the source of truth for application state
- agent communicates by callback, not direct database access
- permissions are enforced server-side
- runtime abstraction is execution-only; repository workspace preparation and
  review execution belong entirely to the agent runtime
- shared coding-agent wrappers return findings only; PR comment publishing and
  callback delivery stay in the agent orchestration layer

## Current maturity notes

Implemented and in active use:

- multi-team repository management
- multi-provider Git integration
- review persistence and retry
- OpenCode-based review execution through the shared runtime-wrapper contract
- Docker and Kubernetes review runtime execution
- OIDC and SAML configuration
- RBAC permission enforcement

Present in architecture but not fully implemented:

- broader work-management integrations such as Jira or Trello
- analytics-oriented system modules beyond current review and audit data
- operator-managed `CogitoReviewInstallation` as the default first-time install path (explicit manifests under `deploy/k8s/` are the reference quick-start)
