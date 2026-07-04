.PHONY: help dev prod prod-down migrate migrate-down openapi lint test build-agent render-opencode-config install pre-commit-install

ifneq (,$(wildcard .env))
include .env
export
endif

COMPOSE := docker compose
COMPOSE_PROD := docker compose -f docker-compose.yaml
AGENT_IMAGE ?= $(or $(COGITO_REVIEW_AGENT_IMAGE),cogito-review-agent:dev)

help:
	@printf "%s\n" \
		"Available targets:" \
		"  help                  Show this help message" \
		"  dev                   Start the development stack with Compose Watch" \
		"  prod                  Local prod-like stack (repo checkout only; not production deploy)" \
		"  prod-down             Stop the local prod-like stack" \
		"  migrate               Run database migrations via Compose" \
		"  migrate-down          Roll back the latest database migration via Compose" \
		"  build-agent           Build the local agent image" \
		"  render-opencode-config Render backend OpenCode config on the host" \
		"  openapi               Export OpenAPI and regenerate frontend types" \
		"  lint                  Auto-fix lint, format Python, and typecheck frontend" \
		"  test                  Run unit tests (shared, backend, agent, frontend)" \
		"  install               Sync deps and install git pre-commit hooks" \
		"  pre-commit-install    Alias for install"

# --- Stack lifecycle (Docker Compose only; local / contributor workflows) ---

dev: build-agent
	$(COMPOSE) watch

prod:
	$(COMPOSE_PROD) pull
	$(COMPOSE_PROD) up -d --wait

prod-down:
	$(COMPOSE_PROD) down

# --- Init / maintenance (runs via Compose services) ---

migrate:
	$(COMPOSE) run --build --rm migrate

migrate-down:
	$(COMPOSE) --profile tools run --build --rm migrate-down

render-opencode-config: migrate
	cd backend && uv run cogito-review config render-opencode

build-agent:
	docker build -f agent/Dockerfile \
		--build-arg VERSION=$(or $(VERSION),dev) \
		--build-arg BUILD_DATE=$(BUILD_DATE) \
		--build-arg VCS_REF=$(VCS_REF) \
		-t $(AGENT_IMAGE) \
		.

# --- Developer tooling (host uv/yarn; not part of runtime stack) ---

openapi:
	cd backend && uv run python -c "import json; from app.main import create_app; app = create_app(); open('../openapi.json', 'w').write(json.dumps(app.openapi(), indent=2))"
	cd frontend && yarn openapi:generate

lint:
	cd shared && uv run ruff check --fix . && uv run ruff format .
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd agent && uv run ruff check --fix . && uv run ruff format .
	cd frontend && yarn eslint --fix . && yarn typecheck

test:
	cd shared && uv run pytest
	cd backend && uv run pytest -m "not integration"
	cd agent && uv run pytest
	cd frontend && yarn test

install: pre-commit-install

pre-commit-install:
	uv sync --locked --group dev
	cd shared && uv sync --locked --all-groups
	cd backend && uv sync --locked --all-groups
	cd agent && uv sync --locked --all-groups
	cd frontend && corepack enable yarn && yarn install --frozen-lockfile
	uv run pre-commit install
