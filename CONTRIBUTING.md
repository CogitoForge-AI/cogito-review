# Contributing to Cogito Review

This project welcomes contributions in the form of pull requests.
For clear bug fixes, typo fixes, or small documentation improvements, feel free
to open a pull request directly.
For new features, architectural changes, new integrations, or changes that may
affect APIs, schemas, authentication, authorization, or review execution, please
open an issue or discussion first so we can agree on the direction before work
begins.

See also [AI_POLICY.md](AI_POLICY.md) if you will be using AI to help prepare
your contribution.

## Before You Start

Cogito Review is a workspace monorepo with several runtime boundaries:

- `backend/`: FastAPI API, services, persistence, auth, and worker entrypoints
- `agent/`: isolated review runner and MCP server
- `shared/`: shared Python package used by backend and agent
- `frontend/`: React SPA
- `docs/`: product, architecture, and operations documentation

If you are changing review execution behavior, keep in mind that the backend,
worker, agent, and provider layers are intentionally separated. Please review
[docs/architecture-overview.md](docs/architecture-overview.md) and
[docs/development.md](docs/development.md) before making changes that cross
package boundaries.

## Prerequisites

The recommended development workflow is Docker-based and uses the repository
tooling directly.

Install the following first:

- Docker Compose v2.22+ for the local stack
- [uv](https://docs.astral.sh/uv/) for Python dependency management
- Node.js 22+ for frontend tooling and generated API types

Next, create a fork of the repository, clone it locally, and enter the project
directory.

## Local Development Setup

Copy the example environment file and start the development stack:

```bash
cp .env.example .env
make dev
```

This starts the backend API, frontend dev server, worker, PostgreSQL, and
Redis. The development setup uses Docker Compose Watch for reloads and image
rebuilds where needed.

Useful local URLs:

- `http://localhost:5173` - frontend
- `http://localhost:8000/docs` - OpenAPI / Swagger
- `http://localhost:8000/api/v1/health` - health check

For more detailed development setup, environment variables, and architecture
notes, see [docs/development.md](docs/development.md).

## Developing

At this point, you are ready to start developing.
Some things to keep in mind while working on Cogito Review:

- Follow the existing layering and boundaries in the monorepo
- Keep route handlers small, place business logic in services, and keep SQL in
  repositories
- Use generated API types on the frontend instead of handwritten response
  shapes
- Keep agent execution one-shot and database-independent
- Avoid unrelated refactors in the same pull request

Before each commit, you should:

1. Run the relevant checks and ensure they pass
2. Add or update tests for new behavior where practical
3. Regenerate OpenAPI-derived frontend types if the backend contract changed
4. Consider whether your change should also update documentation

These steps are described below.

### Linting

Run the repository lint target:

```bash
make lint
```

This runs Ruff with auto-fix and formatting for the Python packages, plus ESLint
and frontend type checking.

CI runs equivalent checks in verify-only mode, so please run `make lint`
locally before opening a pull request.

### Tests

Run the main test suite with:

```bash
make test
```

This covers:

- `shared`: pytest
- `backend`: pytest excluding integration tests
- `agent`: pytest
- `frontend`: `yarn test`, which currently performs frontend type checks

New behavior should ideally come with tests and should not break the existing
suite.

If your change affects database behavior, migrations, repository integration
behavior, or review execution flows that rely on PostgreSQL-backed state, also
run backend integration tests:

```bash
cd backend && uv run pytest -m integration
```

CI runs this integration suite in a dedicated job.

### API Contracts and Generated Files

If your change modifies backend request or response schemas, routes, or OpenAPI
output, regenerate the frontend API types:

```bash
make openapi
```

Do not hand-edit generated files such as
`frontend/src/api/generated/schema.ts`.

If you add or change a database-backed feature, use forward migrations in
`backend/migrations/` and ensure they apply cleanly.

### Consider Documentation

Consider whether the change you made would benefit from documentation.
If the change affects contributor workflow, setup, architecture, runtime
behavior, deployment, security, observability, integrations, or any user-facing
feature, the answer is usually yes.

Repository documentation lives in `docs/`, with top-level entry points in
[README.md](README.md), [docs/development.md](docs/development.md), and
[docs/architecture-overview.md](docs/architecture-overview.md).

## Branches and Pull Requests

For day-to-day development, start from the latest `main` unless a maintainer
asks for a different base:

```bash
git fetch origin
git checkout main
git pull origin main
git checkout -b feature/my-change
```

Use a short descriptive branch name such as:

- `feature/` for new capabilities
- `fix/` for bug fixes
- `refactor/` for internal changes without user-visible behavior
- `chore/` for tooling or dependency updates

Before opening a pull request:

1. `make lint` passes
2. `make test` passes
3. Run `cd backend && uv run pytest -m integration` if your change touches
   database-backed or integration-heavy behavior, or be prepared to rely on the
   CI integration job
4. Run `make openapi` if HTTP contracts changed
5. Ensure new migrations apply cleanly if you added them
6. Update documentation when needed

When creating the pull request:

- target `main` for normal feature work
- include a clear summary of what changed and why
- link any relevant issue or discussion
- include a test plan
- include screenshots for UI changes when helpful
- call out migrations, config changes, or breaking behavior explicitly

## Code Review

When you create a pull request, GitHub Actions will run the checks defined in
[.github/workflows/ci.yml](.github/workflows/ci.yml).
If checks fail, please try to fix them before requesting a detailed review.

After checks pass, a maintainer will review your change.
There may be some discussion, and in most cases a few iterations will be needed
to find the right solution.
Smaller, focused pull requests are much easier to review and merge than large
mixed-scope changes.
