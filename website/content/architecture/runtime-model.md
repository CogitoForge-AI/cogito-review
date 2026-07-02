---
title: Runtime model
order: 2
---

# Runtime model

Cogito Review separates product state from review execution.

The backend and worker decide **what** should run. The runtime backend decides **how** to submit that execution. The agent then performs the repository-local review work.

## Docker runtime today

The working runtime backend in the current product is Docker.

In Docker mode:

1. the worker builds a generic review execution request
2. the Docker runtime provider translates it into a Docker-specific execution spec
3. the worker launches a one-shot agent container through the Docker Engine API
4. the agent prepares the repository, runs the review, publishes comments, and sends callbacks

This is the runtime path that should be assumed for real deployments today.

## Kubernetes runtime direction

The repository also contains a Kubernetes runtime abstraction and operator-oriented execution model.

In the intended Kubernetes flow:

1. the worker builds a generic execution request
2. the Kubernetes runtime adapter translates it into Kubernetes execution data
3. the adapter creates or updates supporting secret material and a review execution custom resource
4. the operator reconciles the actual Kubernetes job and supporting resources
5. the agent still performs repository-local execution and reports back through callbacks

## Why the runtime abstraction exists

The abstraction keeps the product logic stable across installation modes:

- webhook ingestion remains in the backend
- review persistence remains in PostgreSQL
- provider resolution remains in backend services
- repository-local execution remains inside the agent

Only the submission backend should change between Docker and Kubernetes.

## Important execution boundaries

The runtime backend is responsible for:

- accepting a generic execution request
- translating it into backend-specific execution data
- submitting the execution to the selected backend
- returning submission metadata

The runtime backend is not responsible for:

- fetching repository diffs directly
- managing local git commands on behalf of providers
- publishing review comments
- persisting review findings directly

Those concerns live in the agent and backend orchestration layers.

## Callback model

The agent reports review lifecycle and findings to the backend through an authenticated callback endpoint.

This means:

- the agent can remain database-independent
- review state mutation stays centralized in the backend
- runtime isolation is easier to reason about

## Maturity summary

- Docker runtime provider: implemented and working
- Kubernetes runtime direction: architected, partially implemented, not positioned here as production-complete
