# Contributing

Thanks for helping improve Cogito Review. This guide covers local development, configuration, and the conventions we follow.

## Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11+, FastAPI, asyncpg, Celery, Typer (`cogito-review` CLI) |
| Frontend | React 19, Vite, TanStack Router/Query/Table, shadcn/ui |
| Database | PostgreSQL (dbmate migrations) |
| Agent | [OpenCode](https://opencode.ai/) + MCP toolbase (Git/CI) |

Production ships as a single Docker image (API + bundled SPA).

## Prerequisites

- Docker Compose v2.22+ (`watch` support for file sync)
- [uv](https://docs.astral.sh/uv/) and Node.js 22+ for host-side lint, test, and OpenAPI generation

## Getting started

### Docker dev (recommended)

Full stack with Vite HMR, Uvicorn `--reload`, and Docker Compose Watch. Migrations, OpenCode config, and agent image build run automatically on startup.

```bash
cp .env.example .env
make dev
make install            # optional: sync deps + install git pre-commit hooks
```

| URL | Service |
|-----|---------|
| http://localhost:5173 | Frontend (HMR) |
| http://localhost:8000/docs | OpenAPI / Swagger |
| http://localhost:8000/api/v1/health | Health check |

`make dev` merges [`docker-compose.yaml`](docker-compose.yaml) with [`docker-compose.override.yaml`](docker-compose.override.yaml). Bind mounts enable instant reload; `develop.watch` rebuilds images when root `uv.lock` or `yarn.lock` change. After changing Python dependencies in `shared/`, `backend/`, or `agent/`, run `uv lock` from the repo root.

On Docker Desktop (macOS/Windows), set `CHOKIDAR_USEPOLLING=true` in `.env` if HMR misses file changes.

### Local prod-like stack

```bash
cp .env.example .env
make prod   # docker compose -f docker-compose.yaml pull && up -d --wait
```

This target is for contributors who already have the repository checked out. It is **not** the production install path — production deploys from [`deploy/docker/`](../deploy/docker/) (images only; no `make prod`). See [docs/deployment.md](docs/deployment.md).

`make prod` uses only the base compose file; `docker-compose.override.yaml` is not merged. Init jobs (migrate, opencode config, agent image) run automatically before `app` and `worker` start.

## Compose layout

| File | Purpose |
|------|---------|
| [`docker-compose.yaml`](docker-compose.yaml) | `api`, `worker`, `db`, `redis` (+ one-shot `migrate`); GHCR images; agent spawned by worker |
| [`docker-compose.override.yaml`](docker-compose.override.yaml) | Dev: selects Dockerfile build targets, overrides commands, enables reload/HMR and Compose Watch |
| [`Dockerfile`](Dockerfile) | Multi-stage image definitions for production bundle and dev build targets |

Docker dev stack services: `api`, `web`, `worker`, `redis`, `db`. `make dev` builds the agent image locally (`cogito-review-agent:dev`) first; the worker mounts `/var/run/docker.sock` and spawns a one-shot agent container per review via `docker run` when a PR arrives.

## Review execution flow

1. Webhook or retry enqueues `review.run` with a `review_id`.
2. Celery worker calls `prepare_review_job` ([`backend/app/services/review_job_prepare.py`](backend/app/services/review_job_prepare.py)) to resolve repo integration + LLM provider and build the agent env dict.
3. Docker runtime starts `cogito-review-agent review run --review-id <uuid>` with that env.
4. Agent materializes OpenCode config from env, ensures a git worktree from the shared repo mirror, executes the review, and POSTs lifecycle events + findings to the callback URL (`COGITO_REVIEW_CALLBACK_*`). The API persists them via `POST /api/v1/agent/review-events`.

**Workspace layout** (named volume `review_workspaces`, mounted at `/workspaces`):

```
/workspaces/<git-provider>/<owner__repo>/
  mirror/                         # bare repo — shared across PRs
  worktrees/pr-<N>-<sha7>/        # per-review checkout (removed after review)
```

Agent containers materialize ephemeral OpenCode config from `COGITO_REVIEW_*` env at review time ([`agent/app/services/opencode_config.py`](agent/app/services/opencode_config.py)). Optional `opencode.generated.json` on the host is debug output from `make render-opencode-config` or API settings sync.

## Environment variables

Copy [`.env.example`](.env.example) to `.env`. The Makefile, backend (`pydantic-settings`), and Compose all read it.

### Application

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | Postgres connection string |
| `VITE_API_URL` | Frontend API base (default `/api/v1`) |
| `VITE_API_PROXY_TARGET` | Vite proxy target (`http://api:8000` in Docker dev) |
| `CHOKIDAR_USEPOLLING` | Polling file watcher for Vite on Docker Desktop |
| `APP_PORT` | Backend port (default `8000`) |
| `WEB_PORT` | Frontend dev port (default `5173`) |

### Infrastructure (`COGITO_REVIEW_*`)

These are infrastructure-only. Repo credentials and LLM profiles are stored in Postgres (Settings UI).

| Variable | Description |
|----------|-------------|
| `COGITO_REVIEW_CELERY_BROKER_URL` | Redis broker URL |
| `COGITO_REVIEW_DOCKER_HOST` | Docker Engine URL; empty = auto-detect per platform |
| `COGITO_REVIEW_GIT_IMAGE` | Minimal git image (default `alpine/git:latest`) |
| `COGITO_REVIEW_AGENT_CALLBACK_URL` | URL agent containers POST review events to (Compose: `http://api:8000/api/v1/agent/review-events`) |
| `COGITO_REVIEW_AGENT_CALLBACK_SECRET` | Shared HMAC secret for callback auth |

GitHub tokens, webhook secrets, and LLM provider credentials are **not** infrastructure env vars — configure them in Postgres via **Settings** (`/settings`).

The bundled MCP server runs over stdio when started with `cogito-review-agent serve` (OpenCode spawns it as a subprocess during review).

### Dynamic settings (database)

Configured via **Settings** (`/settings`) or the API:

- **LLM providers** — `GET/POST /api/v1/settings/llm-providers`, `PUT/DELETE .../{id}`
- **Repositories** — `GET/POST /api/v1/settings/repos`, `PUT/DELETE .../{id}`

Saving LLM providers may regenerate `opencode.generated.json` on the API host for debugging; the job worker injects per-review LLM credentials into agent containers via env at spawn time.

## CLI modes

```bash
cd backend && uv run cogito-review backend run
cd backend && uv run cogito-review job worker
cd agent && uv run cogito-review-agent review run --review-id <uuid>
cd agent && uv run cogito-review-agent serve
```

## Project structure

```
backend/
  app/
    api/v1/           # Versioned HTTP routes
    repositories/     # asyncpg data access (dataclass rows)
    schemas/          # Pydantic models
    services/         # Business logic
    providers/        # Swappable LLM, Git, CI, runtime adapters
    jobs/             # Celery tasks
    cli/              # Typer commands
  migrations/         # dbmate SQL (-- migrate:up / migrate:down)
  tests/
agent/
  skills/code-reviewer/  # OpenCode review skill (bundled in agent image)
  app/
    mcp/              # MCP server
    toolbase/         # MCP Git/CI tools
    providers/        # GitHub Git + CI adapters
    cli/              # cogito-review-agent CLI
  docker/             # entrypoint, opencode config
  Dockerfile
  tests/
frontend/
  src/
    routes/           # TanStack Router file-based routes
    api/              # HTTP client + generated OpenAPI types
    hooks/            # TanStack Query hooks
    components/ui/    # shadcn components
.agents/skills/       # IDE/dev agent skills (agentskills.io)
docs/                 # Architecture diagrams
```

### Provider abstractions

Implementations live behind protocols in `backend/app/providers/`:

| Module | Purpose |
|--------|---------|
| LLM | OpenAI-compatible providers via OpenCode |
| Git | GitHub (clone, diff, webhook) |
| CI | GitHub Actions status |
| Runtime | Docker (Kubernetes planned) |

## Adding a feature

1. Add SQL migration in `backend/migrations/` (dbmate format)
2. Add repository in `backend/app/repositories/`
3. Add Pydantic schemas in `backend/app/schemas/`
4. Add route in `backend/app/api/v1/` and register in `backend/app/api/router.py`
5. Add TanStack Query hook in `frontend/src/hooks/`
6. Add page under `frontend/src/routes/`
7. Run `make openapi` to refresh TypeScript types
8. Run `make lint` and `make test`

## Code style

### Python

- Ruff: line length 88, target Python 3.11; rules `E`, `F`, `I`, `UP`
- Use `uv run` for all commands inside `backend/`
- Repositories return frozen `@dataclass` rows; services hold business logic
- Async throughout: asyncpg, httpx, FastAPI `async def` handlers

### TypeScript

- Strict TypeScript; `@/` alias maps to `src/`
- React Compiler enabled — avoid unnecessary manual `memo`/`useMemo`
- Data fetching via TanStack Query hooks, not ad-hoc `useEffect` + `fetch`
- API types from `src/api/generated/schema.ts` (generated — do not edit)
- shadcn/ui New York style (`frontend/components.json`)
- Do not hand-edit `routeTree.gen.ts` (TanStack Router plugin)

## Testing and linting

```bash
make lint          # auto-fix lint, format Python, ESLint --fix, typecheck
make test          # unit tests (shared, backend, agent, frontend)
make openapi       # export OpenAPI + regenerate TS types
```

### Pre-commit hooks

Install once after cloning (requires `uv` and Node.js 22+):

```bash
make install
```

On every `git commit`, hooks run basic file hygiene checks, then `make lint` and `make test`. Run the same suite manually with:

```bash
uv run pre-commit run --all-files
```

Backend integration tests (not in `make test`):

```bash
cd backend && uv run pytest -m integration
```

## Common commands

| Command | Description |
|---------|-------------|
| `make dev` | Docker dev with Compose Watch |
| `make prod` | Local prod-like stack from repo root (not production deploy) |
| `make prod-down` | Stop the local prod-like stack |
| `make migrate` / `make migrate-down` | dbmate up / down via Compose |
| `make render-opencode-config` | Regenerate `opencode.generated.json` on host (optional debug) |
| `make build-agent` | Build agent image locally (`docker build`) |
| `make lint` | Auto-fix lint, format Python, ESLint --fix, typecheck |
| `make test` | Unit tests (shared, backend, agent, frontend) |
| `make install` | Sync workspace deps and install git pre-commit hooks |
| `make pre-commit-install` | Alias for `make install` |

## Pull requests

CI runs on every pull request ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): lint, unit tests, integration tests (Postgres), and a Docker build smoke check. Merging to `main` triggers a publish workflow that pushes `ghcr.io/cogitoforge-ai/cogito-review` and `ghcr.io/cogitoforge-ai/cogito-review-agent` after CI passes. See [RELEASING.md](RELEASING.md) for the full Git flow and release process.

Before opening a PR:

1. `make lint` passes
2. `make test` passes
3. For DB or migration changes, also run `cd backend && uv run pytest -m integration` locally or rely on the CI integration job
4. `make openapi` if API contracts changed
5. Migrations apply cleanly with `make migrate`

Commit messages: concise, imperative, explain *why*.

## Security notes

- Validate webhook payloads (GitHub HMAC) — endpoint: `POST /api/v1/webhooks/github`
- Do not commit `.env`, tokens, or webhook secrets
- Keep dynamic credentials in Postgres (Settings), not in source code
- Worker uses Docker socket for isolated git — keep runtime images minimal

## Further reading

- [RELEASING.md](RELEASING.md) — Git flow, PR process, semver releases, GHCR publish
- [AGENTS.md](AGENTS.md) — context for AI coding agents
- [`docs/architecture.svg`](docs/architecture.svg) — system architecture
- [`docs/flow.svg`](docs/flow.svg) — review flow
