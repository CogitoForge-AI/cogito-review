---
title: Bitbucket Cloud integration
order: 6
---

# Bitbucket Cloud integration

Cogito Review connects to **Bitbucket Cloud** using the same two-layer model as GitLab and Azure DevOps:

| Layer | Bitbucket method | Where in the UI |
| --- | --- | --- |
| **Team Git connection** | OAuth only | **Team → Git Connections → Connect Bitbucket** |
| **Repository integration** | OAuth (recommended) or App Password | **Settings → Repositories → Add → Bitbucket** |

OAuth and App Password repository integrations can coexist on the same team (separate connections per method).

Unlike GitHub App (one App per deployment, created by the platform operator), **each team admin registers an OAuth consumer in their Bitbucket workspace** and enters OAuth Key and Secret in the product UI. No Bitbucket OAuth credentials are stored in server environment variables.

## How it fits together

```text
┌─────────────────────┐     creates OAuth consumer   ┌──────────────────────┐
│ Team admin          │ ───────────────────────────► │ Bitbucket workspace  │
│ (product UI)        │     (Workspace settings)     │ OAuth consumers      │
└─────────┬───────────┘                              └──────────┬───────────┘
          │ Connect Bitbucket (OAuth)                             │
          ▼                                                       │
┌─────────────────────┐                                           │
│ Cogito Review       │ ◄──────── OAuth + API + webhooks ─────────┤
│ (API + worker)      │                                           │
└─────────┬───────────┘                                           │
          │                                                       │
          ▼                                                       ▼
┌─────────────────────┐                              ┌──────────────────────┐
│ Add repository      │ ── OAuth or App Password ──► │ Bitbucket repository │
│ (Settings UI)       │                              │ + repo webhook       │
└─────────────────────┘                              └──────────────────────┘
```

| Role | What they do | Needs Bitbucket OAuth secret in server env? |
| --- | --- | --- |
| **Platform operator** | Set `COGITO_REVIEW_PUBLIC_API_URL`, `COGITO_REVIEW_FRONTEND_URL`, encryption key; ensure API is reachable for OAuth callback and Bitbucket webhooks | No Bitbucket consumer credentials |
| **Team admin** | Create OAuth consumer, connect under **Git Connections**, add repositories | No (credentials stored encrypted per connection) |
| **Developer** | Open or update pull requests; reply `Helpful` / `Not Helpful` on AI comment threads | No |

---

## Prerequisites

1. **Cogito Review API URL** reachable from browsers (OAuth redirect) and from Bitbucket (webhooks).
2. **`COGITO_REVIEW_FRONTEND_URL`** — redirect target after OAuth (`https://review.example.com` or `http://localhost:5173` in dev).
3. **`COGITO_REVIEW_PUBLIC_API_URL`** (recommended in production; required for Bitbucket Cloud webhooks when the API hostname is internal):
   - OAuth callback host Bitbucket redirects to after authorization.
   - Webhook URL host Bitbucket uses for repository hooks (`/api/v1/webhooks/bitbucket/{integration_id}`).
4. **`COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`** on API and worker — encrypts OAuth tokens and App Passwords at rest.

For local development against **Bitbucket Cloud**, set `COGITO_REVIEW_PUBLIC_API_URL` to an HTTPS tunnel (for example ngrok) forwarding to port `8000`. Bitbucket rejects webhooks pointing at `localhost` or private addresses.

---

## Step 1 — Platform operator: server configuration

Set on **API and worker**:

| Variable | Purpose |
| --- | --- |
| `COGITO_REVIEW_FRONTEND_URL` | Browser redirect after OAuth callback |
| `COGITO_REVIEW_PUBLIC_API_URL` | Public API origin for OAuth callback + Bitbucket webhooks |
| `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` | Encrypt connection secrets (OAuth refresh tokens, App Passwords) |

OAuth callback URL format:

```text
{COGITO_REVIEW_PUBLIC_API_URL}/api/v1/bitbucket/oauth/callback
```

The UI shows the exact value under **Connect Bitbucket** (from `GET /api/v1/bitbucket/oauth/redirect-uri`).

Restart API and worker after changing these variables.

---

## Step 2 — Team admin: OAuth consumer on Bitbucket

Create an OAuth consumer in the target Bitbucket workspace:

1. **Workspace settings → OAuth consumers → Add consumer**

| Field | Value |
| --- | --- |
| **Name** | e.g. `Cogito Review` |
| **Callback URL** | Exact URI from the Connect Bitbucket dialog |
| **URL** (optional) | Product or docs link |
| **This is a private consumer** | **No** (standard authorization-code flow) |

### Required permissions

Enable these permissions on the consumer (Bitbucket maps them to API scopes):

| Permission (UI) | Scope | Used for |
| --- | --- | --- |
| **Account** — Read | `account` | Identify the authorizing user |
| **Repositories** — Read | `repository` | Clone/fetch source, read commit build statuses |
| **Pull requests** — Read | `pullrequest` | Read PR metadata and diffs |
| **Pull requests** — Write | `pullrequest:write` | Post inline and summary review comments |
| **Webhooks** — Read and write | `webhook` | Auto-provision repository webhooks |
| **Pipelines** — Read | `pipeline` | Optional — read pipeline CI context in the agent |

Permissions are configured on the **OAuth consumer**, not passed in the authorize URL. After you add or change permissions, team members must **disconnect and reconnect** the Bitbucket connection so Bitbucket issues a new token with the updated scopes.

Save **Key** and **Secret** — paste them into Cogito Review once (stored encrypted on the team connection).

### Workspace slug (important)

The **Team Git connection** stores the Bitbucket **workspace slug** in `instance_url` (for example `acme-corp`), **not** a full URL such as `https://bitbucket.org/acme-corp`.

Repository paths use `workspace/repo` (for example `acme-corp/backend-api`). The workspace on the connection must match the workspace prefix of repositories you add.

---

## Step 3 — Team admin: connect Bitbucket (OAuth)

1. Sign in as a team admin with **`git_connection.manage`**.
2. Open **Team → Git Connections → Connect provider → Bitbucket**.
3. Enter **Workspace slug**, **OAuth Key**, and **OAuth Secret**.
4. Click **Connect with Bitbucket** and complete authorization on Bitbucket.

**Expected result:** redirect back to **Team → Git Connections** with toast **Bitbucket connected**; connection row shows `auth_type: OAuth` and the workspace slug.

Token refresh is handled automatically; the worker reads encrypted credentials from `git_provider_connections`.

If connection fails after OAuth with a validation error, check that the workspace slug matches your Bitbucket workspace and that the OAuth consumer permissions include repository and pull request access.

---

## Step 4 — Team admin: add a repository

Open **Settings → Repositories → Add repository → Bitbucket**.

### Option A — Bitbucket OAuth (recommended)

1. Select tab **Bitbucket OAuth**.
2. Choose the team OAuth connection (workspace shown on the connection row).
3. Pick a repository from the list (requires OAuth repository read access).
4. Submit — Cogito Review validates credentials and **creates a Bitbucket repository webhook** automatically.

Webhook URL pattern:

```text
{webhook_base}/api/v1/webhooks/bitbucket/{integration_id}
```

Events provisioned automatically:

- `pullrequest:created`
- `pullrequest:updated`
- `pullrequest:comment_created` (analytics — threaded `Helpful` / `Not Helpful` replies)

Requirements:

- OAuth token with **webhook** write permission.
- `COGITO_REVIEW_PUBLIC_API_URL` must be HTTPS and reachable from Bitbucket's servers (use a tunnel in local dev).

No manual webhook secret is required in the UI for OAuth integrations (HMAC secret is managed by Bitbucket on the provisioned hook).

### Option B — App Password

1. Select tab **App Password**.
2. Enter **workspace/repo** (for example `acme-corp/backend-api`).
3. Enter a Bitbucket **App Password** with repository read, pull request read/write, and webhook administration as needed.
4. Enter the **webhook secret** you configure on the Bitbucket repository webhook.
5. Submit — Cogito Review creates or reuses an App Password team connection.

Configure the Bitbucket repository webhook manually:

| Field | Value |
| --- | --- |
| **URL** | `{webhook_base}/api/v1/webhooks/bitbucket/{integration_id}` |
| **Triggers** | Pull request created, Pull request updated, Pull request comment created |
| **Secret** | Value entered in the repository dialog |

App Password integrations do **not** use the **Team → Git Connections** OAuth flow for the connection itself (credentials are stored on the inline PAT connection).

---

## Review and agent flow

After a qualifying pull request event:

1. **Webhook** → backend validates HMAC and enqueues a review job.
2. **Worker** → starts a one-shot **agent** container with OAuth token from the team connection.
3. **Agent** → fetches PR metadata and CI summary, prepares a local git mirror/worktree (fetches the PR source branch), runs the review agent, posts inline + summary comments.
4. **Callback** → agent reports findings; backend stores findings and comment artifact IDs for analytics.

CI context:

- Commit **build statuses** use the `repository` scope.
- **Pipelines** API uses the `pipeline` scope. If the token lacks pipeline access or the repo does not use Bitbucket Pipelines, the agent continues without pipeline details (no review failure).

---

## Helpful / Not Helpful feedback

To rate an AI inline comment in the Cogito Review UI:

1. Reply **directly on the AI comment thread** on Bitbucket (not a new top-level PR comment).
2. Use an exact keyword (case-insensitive): `Helpful` or `Not Helpful`.
3. Optional trailing punctuation (`.`, `!`, `?`) is ignored.

Bitbucket may store short replies as markdown inline code (for example `` `Helpful` ``). Cogito Review normalizes surrounding backticks before classifying feedback.

The review detail page shows per-finding `feedback_state`: `unrated`, `helpful`, or `not_helpful`.

Requires `pullrequest:comment_created` on the repository webhook (auto-provisioned for OAuth integrations).

---

## Local development

| Concern | Guidance |
| --- | --- |
| **OAuth redirect** | `COGITO_REVIEW_PUBLIC_API_URL` must match the callback URL registered on the OAuth consumer (often an ngrok HTTPS URL) |
| **Bitbucket webhooks** | Use ngrok: `COGITO_REVIEW_PUBLIC_API_URL=https://abc123.ngrok-free.app` |
| **Frontend** | `COGITO_REVIEW_FRONTEND_URL=http://localhost:5173` with CORS configured for dev |
| **Agent image** | Run `make build-agent` after shared package changes; worker uses `COGITO_REVIEW_AGENT_IMAGE` |
| **Docker Compose** | Pass env vars to **api** and **worker**; use `make dev` so code changes sync to containers |

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| **Bitbucket connected toast missing; `bitbucket_error` in URL** | OAuth token exchange or workspace validation failed | Check callback URL matches consumer; verify workspace slug; check API logs |
| **Connection list empty after OAuth** | `redirect_uri` mismatch on token exchange (fixed in current releases) | Ensure API is on latest code; callback URL identical on consumer and server |
| **Webhook provision failed** | Bitbucket cannot reach webhook URL | Set `COGITO_REVIEW_PUBLIC_API_URL` to public HTTPS tunnel |
| **403 on Pipelines in agent logs** | Missing `pipeline` scope on token | Add Pipelines Read on consumer, **reconnect** OAuth |
| **Review fails on git fetch** | Stale mirror or wrong ref fetch | Retry review; ensure `repository` read scope; agent fetches PR source branch |
| **Helpful reply not shown on finding** | Reply not on AI thread, wrong keyword, or webhook 404 | Reply on AI inline thread with `Helpful`; ensure webhook URL uses current `{integration_id}`; remove stale hooks pointing at deleted integrations |
| **Webhook 404 in API logs** | Old integration UUID in Bitbucket hook URL | Delete obsolete webhooks on Bitbucket; use URL from current repository integration |
| **Review fails: missing credentials** | Worker cannot decrypt secrets | Set same `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` on API and worker |

---

## Analytics events

The same repository webhook URL ingests review enqueue and analytics events. Ensure **Pull request comment created** is enabled (included in OAuth auto-provision).

Lifecycle events such as `pullrequest:fulfilled` can be added manually for merge metrics but are not required for review enqueue.

---

## Checklist

**Platform operator**

- [ ] `COGITO_REVIEW_FRONTEND_URL` set on API and worker
- [ ] `COGITO_REVIEW_PUBLIC_API_URL` set for Bitbucket Cloud webhooks and OAuth callback
- [ ] `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` identical on API and worker
- [ ] API and worker restarted after env changes
- [ ] Agent image built (`make build-agent`) for local Docker worker

**Team admin (OAuth path)**

- [ ] OAuth consumer with correct callback URL and permissions (`repository`, `pullrequest`, `pullrequest:write`, `webhook`, `account`; `pipeline` recommended)
- [ ] **Team → Git Connections → Connect Bitbucket** completed with correct **workspace slug**
- [ ] **Settings → Repositories → Bitbucket OAuth** — repository added; webhook auto-provisioned
- [ ] Test pull request triggers a review
- [ ] Reply `Helpful` on an AI inline comment; finding shows feedback in review detail

**Team admin (App Password path)**

- [ ] **Settings → Repositories → Bitbucket → App Password** — repo + App Password + webhook secret
- [ ] Manual repository webhook with matching URL, secret, and comment events
- [ ] Test pull request triggers a review
