# Review Architecture

This document describes the **review subsystem** in Cogito Review: data model, main classes, runtime flows, and UI mapping. It complements the higher-level [architecture overview](./architecture-overview.md) and the product-oriented [review and findings](./review-and-findings.md) notes.

## Scope

The review subsystem covers:

- creating and tracking review runs (`full_review` and `followup`)
- persisting findings and posted comment artifacts
- dispatching isolated agent execution (Docker or Kubernetes)
- receiving agent lifecycle callbacks
- handling human replies on AI PR comments (follow-up and analytics)
- exposing review data through the REST API and frontend

Out of scope here: RBAC details, Git provider install flows, LLM provider configuration, and Kubernetes CRD internals (see linked docs).

## Mental model

A **review** is one execution record for one repository change context. Two review types share the same `reviews` table:

| `review_type` | Purpose | Produces findings | Posts PR comments |
|---------------|---------|-------------------|-------------------|
| `full_review` | AI code review on a PR/MR revision | Yes (`review_findings`) | Summary + inline comments |
| `followup` | AI reply when a human asks in an AI comment thread | No | One thread reply |

Both types use the same Celery task (`review.run`), the same agent image entrypoint, and the same callback endpoint. The worker and agent branch on `review_type`.

```mermaid
flowchart TB
  subgraph ingress["Ingress"]
    WH[Git webhook]
    RETRY[Manual retry API]
  end

  subgraph backend["Backend (FastAPI + PostgreSQL)"]
    WEB[webhooks.py]
    COORD[comment_events coordinator]
    REPO[ReviewRepository]
    JOB[review.run Celery task]
    CB[review_callback_handler]
  end

  subgraph worker["Worker"]
    DISPATCH[dispatch_review_job]
    PREP[review_job_prepare]
  end

  subgraph agent["Agent container"]
    RUNNER[review_runner]
    FULL[execute_review_logic]
    FU[execute_followup_logic]
    REP[ReviewReporter]
  end

  WH --> WEB
  WEB --> COORD
  COORD -->|followup| REPO
  WEB -->|PR change| REPO
  RETRY --> REPO
  REPO --> JOB
  JOB --> DISPATCH --> PREP --> RUNNER
  RUNNER -->|full_review| FULL
  RUNNER -->|followup| FU
  FULL --> REP
  FU --> REP
  REP -->|POST /review-events| CB
  CB --> REPO
```

## Layered components

### Shared (`shared/coreview_shared/`)

Provider-agnostic contracts used by backend and agent.

| Module / type | Role |
|---------------|------|
| `git/comment_events.py` — `ParsedCommentEvent`, `CommentEventKind` | Normalized comment-reply webhook payload |
| `git/comment_reply.py` — `CommentReplyPublisher` | Protocol to fetch thread messages and post replies |
| `git/comment_reply_parse.py` — `CommentReplyParser` | Provider-specific comment webhook parsing |
| `git/comment_reply_factory.py` | Resolve parser/publisher by `git_provider` |
| `schemas/execution_contracts.py` — `ReviewExecutionRequest`, `FollowupContext` | Worker → runtime execution contract |
| `schemas/review_callback.py` — `ReviewCallbackEvent` | Agent → backend callback contract |
| `agent/protocol.py` — `ReviewAgent` | `run_review(workspace, context)` abstraction |
| `agent/opencode.py` — `OpenCodeAgent` | Current default runtime wrapper |

### Backend (`backend/app/`)

| Module / class | Role |
|----------------|------|
| `api/v1/webhooks.py` — `_enqueue_webhook_review` | Webhook auth, comment routing, full-review dedup, enqueue |
| `api/v1/reviews.py` | List/get/retry reviews; follow-up response enrichment on GET |
| `api/v1/agent_callbacks.py` | HMAC-verified callback ingress |
| `repositories/reviews.py` — `ReviewRow`, `ReviewRepository` | SQL access for reviews and findings |
| `jobs/review.py` — `run_review` | Celery task; calls `dispatch_review_job` |
| `services/review_runner.py` — `dispatch_review_job` | Build execution request, submit to runtime |
| `services/review_job_prepare.py` | Load review + repo + LLM config; build env / `ReviewExecutionRequest` |
| `services/review_callback_handler.py` — `handle_review_callback` | Persist started / completed / failed |
| `services/followup_response_enrichment.py` | Backfill `response_body` from GitHub on GET when missing |
| `services/comment_events/coordinator.py` — `handle_webhook_comment` | Parse comment, resolve artifact, classify, dispatch handlers |
| `services/comment_events/classifier.py` — `classify_event` | `IGNORED` / `ANALYTICS_FEEDBACK` / `AGENT_FOLLOWUP` |
| `services/comment_events/followup_handler.py` — `FollowupCommentHandler` | Create follow-up row + enqueue Celery |
| `services/comment_events/analytics_handler.py` — `AnalyticsCommentHandler` | Record Helpful / Not Helpful engagement |
| `services/review_analytics_events.py` | Persist `review_comment_artifacts` and `review_engagement_events` |
| `schemas/review.py` — `ReviewResponse`, `ReviewFindingResponse` | Public API models |

### Agent (`agent/app/`)

| Module / class | Role |
|----------------|------|
| `services/review_runner.py` — `execute_review_logic` | Full review orchestration |
| `services/comment_followup_runner.py` — `execute_followup_logic` | Follow-up orchestration |
| `services/review_context.py` — `build_review_context` | Workspace prep, agent config, prepared review |
| `services/review_reporter.py` — `ReviewReporter` | Post PR comments, send signed callbacks |

### Frontend (`frontend/src/`)

| Module / component | Role |
|--------------------|------|
| `routes/reviews/index.tsx` | Paginated list; filters: search, status, `review_type`, repo |
| `routes/reviews/$reviewId.tsx` | Detail page; branches on `review_type` |
| `components/reviews/ReviewFindingsPanel.tsx` | Findings for `full_review` |
| `components/reviews/ReviewFollowupPanel.tsx` | Conversation UI for `followup` |
| `components/reviews/ReviewMetadataPanel.tsx` | Shared metadata + type badge |
| `components/reviews/ReviewRunsPanel.tsx` | Prior runs for same PR |
| `components/reviews/review-table-columns.tsx` | Shared table columns + `ReviewTypeBadge` |
| `hooks/use-reviews.ts` | React Query list/detail/retry hooks |

## Data model

### Entity relationship

```mermaid
erDiagram
  teams ||--o{ repo_integrations : owns
  teams ||--o{ reviews : scopes
  repo_integrations ||--o{ reviews : configures
  reviews ||--o{ review_findings : produces
  reviews ||--o{ review_comment_artifacts : posts
  reviews ||--o{ reviews : "parent_review_id (followup)"
  review_findings ||--o| review_comment_artifacts : "optional link"
  review_comment_artifacts ||--o{ review_engagement_events : tracks
  reviews ||--o{ review_engagement_events : tracks

  reviews {
    uuid id PK
    text review_type "full_review | followup"
    text status "pending | running | completed | failed"
    text repo_full_name
    int pr_number
    text head_sha
    uuid team_id FK
    uuid parent_review_id FK "followup only"
    uuid comment_artifact_id FK "followup only"
    text trigger_body "followup only"
    text response_body "followup only"
  }

  review_findings {
    uuid id PK
    uuid review_id FK
    text severity
    text title
    text body
  }

  review_comment_artifacts {
    uuid id PK
    uuid review_id FK
    text remote_comment_id UK
    text comment_kind "inline | summary"
  }
```

### `reviews` — important columns

| Column group | Columns | Notes |
|--------------|---------|-------|
| Identity | `id`, `provider`, `repo_full_name`, `pr_number`, `head_sha` | `head_sha` comes from webhook or parent review for follow-up |
| Lifecycle | `status`, `error_message`, `created_at`, `started_at`, `completed_at` | Transitions driven by agent callbacks |
| Scoping | `team_id`, `repo_integration_id`, `delivery_id` | `delivery_id` dedupes provider redeliveries |
| PR metadata | `pr_title`, `pr_url`, `pr_author`, `base_sha`, `head_ref`, `base_ref` | Enriched on `review.started` / `review.completed` |
| Full review delivery | `summary_comment_posted`, `inline_comments_posted`, `inline_comments_skipped` | Set from callback `result.github` |
| Type | `review_type` | Default `full_review` |
| Follow-up linkage | `parent_review_id`, `comment_artifact_id`, `review_finding_id`, `comment_kind` | Required artifact for follow-up (`reviews_followup_requires_artifact`) |
| Follow-up conversation | `thread_root_remote_comment_id`, `trigger_remote_comment_id`, `trigger_body`, `trigger_actor_login` | Human message that triggered the run |
| Follow-up response | `response_remote_comment_id`, `response_body` | AI reply on PR; body also stored for UI |

### Uniqueness and deduplication

| Constraint | Applies to | Behavior |
|------------|------------|----------|
| `idx_reviews_repo_pr_sha_full` unique `(repo_full_name, pr_number, head_sha)` WHERE `review_type = 'full_review'` | Full reviews | Same PR revision does not spawn duplicate full reviews |
| `idx_reviews_followup_trigger` unique `trigger_remote_comment_id` WHERE `followup` | Follow-ups | One follow-up row per human trigger comment |
| `delivery_id` unique (nullable) | All reviews | Provider redelivery returns existing row |
| Stale recovery | Full reviews only | `is_review_stale` + `reset_for_retry` re-enqueues stuck runs |

Migrations: `001_init.sql` (base), `017_review_analytics.sql` (artifacts + engagement), `030_review_followup_type.sql` (follow-up columns), `031_review_followup_response_body.sql` (`response_body`).

### `review_findings`

Owned by `full_review` runs only in practice. On `review.completed`, the backend **replaces** all findings for that review (`ReviewRepository.replace_findings`).

Severity values from OpenCode: `critical`, `warning`, `info`, `suggestion`.

### `review_comment_artifacts`

Records each AI comment posted to the Git provider (inline or summary). Created when a full review completes and the agent returns `comment_artifacts` in the callback. Used later to:

- match human replies to the correct AI thread (`resolve_comment_artifact`)
- link follow-up reviews back to the originating comment

### `review_engagement_events`

Append-only analytics for feedback keywords (`Helpful`, `Not Helpful`, resolution keywords). Does not enqueue agent work.

## Review lifecycle state machine

```mermaid
stateDiagram-v2
  [*] --> pending: webhook / retry / followup handler
  pending --> running: callback review.started
  running --> completed: callback review.completed
  running --> failed: callback review.failed
  pending --> failed: worker dispatch exhausted retries
```

Status is authoritative in PostgreSQL. The frontend polls every 5s while any visible review is `pending` or `running`.

## Flow: full review (PR change webhook)

```mermaid
sequenceDiagram
  participant GP as Git provider
  participant API as webhooks.py
  participant COORD as comment coordinator
  participant DB as PostgreSQL
  participant Q as Redis / Celery
  participant W as Worker
  participant A as Agent
  participant CB as agent_callbacks

  GP->>API: PR synchronize / opened webhook
  API->>COORD: handle_webhook_comment
  COORD-->>API: IGNORED (not a thread reply)
  API->>DB: dedupe by delivery_id or repo+pr+sha
  API->>DB: INSERT reviews (full_review, pending)
  API->>Q: run_review.delay(review_id)
  Q->>W: review.run
  W->>DB: prepare_review_execution
  W->>A: submit_execution (Docker/K8s)
  A->>A: build workspace, OpenCode code-reviewer
  A->>GP: post inline + summary comments
  A->>CB: review.started
  CB->>DB: status=running, enrich PR metadata
  A->>CB: review.completed + findings + artifacts
  CB->>DB: replace_findings, persist artifacts, status=completed
```

Entry conditions in `_enqueue_webhook_review`:

1. Comment coordinator does **not** classify the event as follow-up or analytics-only.
2. Repository integration is enabled and has an LLM provider.
3. `parse_webhook` returns a PR change event with `head_sha`.
4. No existing non-stale full review for the same `(repo, pr, sha)`.

## Flow: webhook comment routing

Every configured repository webhook passes through the comment coordinator **before** PR-change parsing.

```mermaid
flowchart TD
  START[Webhook received] --> PARSE[CommentReplyParser.parse_comment_event]
  PARSE -->|null| PR[Parse PR change event]
  PARSE -->|ParsedCommentEvent| ART[resolve_comment_artifact]
  ART -->|not found| IGN1[IGNORED: no matching AI comment]
  ART -->|found| CLS[classify_event]
  CLS -->|human + feedback keyword| AF[ANALYTICS_FEEDBACK]
  CLS -->|human + other text| FU[AGENT_FOLLOWUP]
  CLS -->|bot / no artifact| IGN2[IGNORED]
  AF --> H1[AnalyticsCommentHandler]
  FU --> H2[Analytics + FollowupCommentHandler]
  H2 --> ENQ[create_followup + run_review.delay]
  PR --> FULL[create full_review if new revision]
```

Classifier rules (`classifier.py`):

- requires `comment_artifact_id` and `actor_type == "human"`
- exact feedback keywords → analytics only
- everything else on an AI thread → agent follow-up

Follow-up provider support is currently **GitHub only** (`FollowupCommentHandler._FOLLOWUP_PROVIDERS`).

## Flow: comment follow-up

```mermaid
sequenceDiagram
  participant Human
  participant GP as GitHub
  participant API as webhooks.py
  participant FH as FollowupCommentHandler
  participant DB as PostgreSQL
  participant A as Agent (comment-responder)
  participant CB as agent_callbacks

  Human->>GP: reply on AI inline/summary thread
  GP->>API: pull_request_review_comment / issue_comment
  API->>FH: coordinator → FollowupCommentHandler
  FH->>DB: INSERT reviews (followup, pending)
  FH->>A: run_review → comment-responder skill
  A->>GP: fetch thread messages
  A->>A: OpenCode generates reply
  A->>GP: post reply in thread
  A->>CB: review.completed metadata: response_remote_comment_id, response_body
  CB->>DB: update_followup_response + status=completed
```

Follow-up context is passed to the agent via:

- env: `COGITO_REVIEW_REVIEW_TYPE`, `COGITO_REVIEW_FOLLOWUP_CONTEXT`, `COGITO_REVIEW_THREAD_ROOT_REMOTE_COMMENT_ID`, `COGITO_REVIEW_TRIGGER_BODY`, …
- K8s/Docker execution contract: `ReviewExecutionRequest.followup` (`FollowupContext`)

Agent entry branch (`agent/app/services/review_runner.py`):

```text
if review_type == "followup" → execute_followup_logic
else                       → execute_review_logic
```

## Flow: agent callback handling

`POST /api/v1/agent/review-events` (HMAC `X-Review-Signature-256`)

| Event | Full review action | Follow-up action |
|-------|-------------------|------------------|
| `review.started` | `status=running`, update PR metadata | same |
| `review.completed` | replace findings, delivery stats, comment artifacts, token usage | `update_followup_response`, token usage |
| `review.failed` | `status=failed`, error message | same |

Callback metadata (opaque JSON from backend, round-tripped):

- `delivery_id`, `repo_integration_id`, `review_type`
- follow-up: `comment_artifact_id`, `parent_review_id`
- follow-up completion: `response_remote_comment_id`, `response_body`

## Flow: manual retry

`POST /api/v1/reviews/{id}/retry` creates a **new** `full_review` row (does not mutate the failed run). The UI hides retry for `followup` reviews.

## Execution preparation

`prepare_review_execution` loads:

1. `ReviewRow` by id
2. `RepoIntegrationRow` (credentials, prompts, provider)
3. resolved LLM provider for the repo
4. organization settings (timeout, OpenCode agent id, log level)

It returns `ReviewExecutionRequest` (shared contract). For follow-ups:

- `opencode_agent` forced to `comment-responder`
- `followup` block populated from DB columns

Docker mode materializes env vars via `build_agent_environment`. Kubernetes mode uses the same contract through runtime translation (`shared/coreview_shared/runtime/execution/translate.py`).

## REST API surface (review)

| Endpoint | Purpose |
|----------|---------|
| `GET /api/v1/reviews` | Paginated list; filters: `status`, `review_type`, `repo[]`, `pr`, `q` |
| `GET /api/v1/reviews/{id}` | Detail; follow-up may trigger GitHub backfill for `response_body` |
| `POST /api/v1/reviews/{id}/retry` | New full review for same PR context |
| `POST /api/v1/webhooks/...` | Provider-specific ingress (see `webhooks.py`) |
| `POST /api/v1/agent/review-events` | Agent callbacks |

Access is team-scoped via `reviews.team_id` and RBAC actions (`review.read`, `review.rerun`, `review.finding.read`).

## Frontend presentation

```mermaid
flowchart LR
  LIST[reviews/index.tsx] -->|row click| DETAIL[reviews/$reviewId.tsx]
  DETAIL --> META[ReviewMetadataPanel]
  DETAIL -->|full_review| FIND[ReviewFindingsPanel]
  DETAIL -->|followup| FUP[ReviewFollowupPanel]
  DETAIL --> RUNS[ReviewRunsPanel]
```

| `review_type` | Detail panels | List columns |
|---------------|---------------|--------------|
| `full_review` | findings, severity filters, feedback state, re-review button | type badge, findings count, delivery stats |
| `followup` | trigger comment, AI `response_body` (markdown), GitHub links | type badge; no findings column emphasis |

`ReviewTypeBadge`: **Full review** (outline) vs **Follow-up** (info).

## Key environment variables (agent)

| Variable | Full review | Follow-up |
|----------|-------------|-----------|
| `COGITO_REVIEW_REVIEW_ID` | yes | yes |
| `COGITO_REVIEW_REVIEW_TYPE` | omitted (`full_review` default) | `followup` |
| `COGITO_REVIEW_OPENCODE_AGENT` | org default (`code-reviewer`) | `comment-responder` |
| `COGITO_REVIEW_CALLBACK_URL` / `SECRET` / `METADATA` | yes | yes |
| `COGITO_REVIEW_FOLLOWUP_CONTEXT` | — | JSON `FollowupContext` |
| `COGITO_REVIEW_THREAD_ROOT_REMOTE_COMMENT_ID` | — | thread root on provider |

## Package boundaries

```text
Git provider  ←→  shared git providers + comment reply adapters
                     ↑                ↑
                 backend          agent
              (persist state)   (no DB; callback-only)
                     ↓
                 PostgreSQL  ←——  frontend (REST)
```

Design rules:

- **Backend** is the source of truth for review state.
- **Agent** never connects to PostgreSQL; it reports via signed HTTP callbacks.
- **Shared** owns cross-cutting protocols so backend and agent stay aligned.
- **Findings and comment publishing** live in the agent orchestration layer; runtime wrappers return normalized findings only.

## Current limitations

- Follow-up agent replies: **GitHub only** for enqueue; other providers parse analytics feedback but do not create follow-up runs.
- Follow-up rate limiting per thread/PR is deferred (see `followup_handler.py` docstring).
- `docs/database.md` uniqueness note `(repo, pr, sha)` applies only to `full_review` after migration `030`.
- Review history is per-run rows, not a separate aggregated “PR review thread” entity.
- `docs/review-and-findings.md` predates follow-up UI; this document is the reference for follow-up architecture.

## Related documentation

- [Architecture overview](./architecture-overview.md) — system-wide component map
- [Review and findings](./review-and-findings.md) — lifecycle, findings semantics, feedback keywords
- [Database](./database.md) — migration tooling and table index (partially predates follow-up)
- [Agent executor](./agent-executor.md) — container entrypoints and callback-only reporting
- [Worker](./worker.md) — Celery dispatch
- [API design](./api-design.md) — general REST conventions
- [Frontend](./frontend.md) — SPA structure

## Source index (quick navigation)

| Area | Path |
|------|------|
| Webhook ingress | `backend/app/api/v1/webhooks.py` |
| Review REST API | `backend/app/api/v1/reviews.py` |
| Callback ingress | `backend/app/api/v1/agent_callbacks.py` |
| Persistence | `backend/app/repositories/reviews.py` |
| Celery task | `backend/app/jobs/review.py` |
| Comment events | `backend/app/services/comment_events/` |
| Job prepare | `backend/app/services/review_job_prepare.py` |
| Callback handler | `backend/app/services/review_callback_handler.py` |
| Full review agent | `agent/app/services/review_runner.py` |
| Follow-up agent | `agent/app/services/comment_followup_runner.py` |
| Shared contracts | `shared/coreview_shared/schemas/` |
| Review list UI | `frontend/src/routes/reviews/index.tsx` |
| Review detail UI | `frontend/src/routes/reviews/$reviewId.tsx` |
