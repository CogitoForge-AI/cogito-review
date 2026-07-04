---
title: GitLab integration
order: 4
---

# GitLab integration

Cogito Review connects to **GitLab.com** or **self-hosted GitLab** using the same two-layer model as GitHub:

| Layer | GitLab method | Where in the UI |
| --- | --- | --- |
| **Team Git connection** | OAuth only | **Team → Git Connections → Connect GitLab** |
| **Repository integration** | OAuth (recommended) or personal access token (PAT) | **Settings → Repositories → Add → GitLab** |

OAuth and PAT repository integrations can coexist on the same team (separate connections per method and instance).

Unlike GitHub App (one App per deployment, created by the platform operator), **each team admin registers an OAuth application on their GitLab instance** and enters Application ID and Secret in the product UI. No GitLab OAuth credentials are stored in server environment variables.

## How it fits together

```text
┌─────────────────────┐     creates OAuth app    ┌──────────────────────┐
│ Team admin          │ ───────────────────────► │ GitLab instance      │
│ (product UI)        │     (User Settings)      │ gitlab.com or DC     │
└─────────┬───────────┘                          └──────────┬───────────┘
          │ Connect GitLab (OAuth)                            │
          ▼                                                   │
┌─────────────────────┐                                       │
│ Cogito Review       │ ◄──────── OAuth + API + webhooks ─────┤
│ (API + worker)      │                                       │
└─────────┬───────────┘                                       │
          │                                                   │
          ▼                                                   ▼
┌─────────────────────┐                          ┌──────────────────────┐
│ Add repository      │ ── OAuth or PAT tab ───► │ GitLab project       │
│ (Settings UI)       │                          │ + project webhook    │
└─────────────────────┘                          └──────────────────────┘
```

| Role | What they do | Needs GitLab OAuth app secret in server env? |
| --- | --- | --- |
| **Platform operator** | Set `COGITO_REVIEW_PUBLIC_API_URL`, `COGITO_REVIEW_FRONTEND_URL`, encryption key; ensure API is reachable for OAuth callback and GitLab.com webhooks | No GitLab app credentials |
| **Team admin** | Create OAuth app on GitLab, connect under **Git Connections**, add repositories | No (credentials stored encrypted per connection) |
| **Developer** | Open or update merge requests to trigger reviews | No |

---

## Prerequisites

1. **Cogito Review API URL** reachable from browsers (OAuth redirect) and from GitLab (webhooks).
2. **`COGITO_REVIEW_FRONTEND_URL`** — redirect target after OAuth (`https://review.example.com` or `http://localhost:5173` in dev).
3. **`COGITO_REVIEW_PUBLIC_API_URL`** (recommended in production; required for GitLab.com webhooks when the API hostname is internal):
   - OAuth redirect URI host GitLab redirects to after authorization.
   - Webhook URL host GitLab uses for project hooks (`/api/v1/webhooks/gitlab/{integration_id}`).
4. **`COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`** on API and worker — encrypts OAuth tokens and PATs at rest.

For local development against **GitLab.com**, set `COGITO_REVIEW_PUBLIC_API_URL` to an HTTPS tunnel (for example ngrok) forwarding to port `8000`. GitLab.com rejects webhooks pointing at `localhost` or private addresses.

---

## Step 1 — Platform operator: server configuration

Set on **API and worker**:

| Variable | Purpose |
| --- | --- |
| `COGITO_REVIEW_FRONTEND_URL` | Browser redirect after OAuth callback |
| `COGITO_REVIEW_PUBLIC_API_URL` | Public API origin for OAuth callback + GitLab.com webhooks (optional in pure internal/self-hosted setups with reachable API hostname) |
| `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` | Encrypt connection secrets (OAuth refresh tokens, PATs) |

OAuth redirect URI format:

```text
{COGITO_REVIEW_PUBLIC_API_URL or derived host}/api/v1/gitlab/oauth/callback
```

The UI shows the exact value under **Connect GitLab** (from `GET /api/v1/gitlab/oauth/redirect-uri`).

Restart API and worker after changing these variables.

---

## Step 2 — Team admin: OAuth application on GitLab

Create an OAuth application on the target GitLab instance:

1. GitLab.com: **User Settings → Applications** (or a group/application owned by your org if you prefer).
2. Self-hosted: same path on your instance URL.

| Field | Value |
| --- | --- |
| **Name** | e.g. `Cogito Review` |
| **Redirect URI** | Exact URI from the Connect GitLab dialog (see above) |
| **Confidential** | **Yes** (required) |
| **Scopes** | `api`, `read_repository`, `read_user` |

Save **Application ID** and **Secret** — you will paste them into Cogito Review once (stored encrypted on the team connection).

---

## Step 3 — Team admin: connect GitLab (OAuth)

1. Sign in as a team admin with **`git_connection.manage`**.
2. Open **Team → Git Connections → Connect provider → GitLab** (or **GitLab DC** for self-hosted).
3. Enter Application ID and Secret.
4. For self-hosted, enter the instance URL (`https://gitlab.example.com` or internal `http://` URL).
5. Click **Connect with GitLab** and complete authorization on GitLab.

**Expected result:** redirect back to **Team → Git Connections** with toast **GitLab connected**; connection row shows `auth_type: OAuth` and your GitLab username.

Token refresh is handled automatically; the worker reads encrypted credentials from `git_provider_connections`.

---

## Step 4 — Team admin: add a repository

Open **Settings → Repositories → Add repository → GitLab** (or **GitLab DC**).

### Option A — GitLab OAuth (recommended)

1. Select tab **GitLab OAuth**.
2. Choose the team OAuth connection.
3. Pick a project from the repository list (requires API access via OAuth scopes).
4. Submit — Cogito Review validates credentials and **creates a GitLab project webhook** automatically.

Webhook URL pattern:

```text
{webhook_base}/api/v1/webhooks/gitlab/{integration_id}
```

Events provisioned: **Merge request events**, **Comments** (note hook for analytics).

Requirements:

- **Maintainer** or **Owner** on the GitLab project (webhook creation).
- GitLab.com: `COGITO_REVIEW_PUBLIC_API_URL` must be HTTPS and reachable from GitLab's servers.

No manual webhook signing token is required in the UI for OAuth integrations.

### Option B — Personal access token

1. Select tab **Personal access token**.
2. Enter **group/project** path (e.g. `acme-corp/backend-api`).
3. Enter a GitLab PAT with `api` or `read_api` scope (and permission to read the project and post MR notes).
4. Enter the **webhook signing token** (`whsec_...`) you will configure on the GitLab project webhook.
5. Submit — Cogito Review creates or reuses a PAT team connection for that instance.

Configure the GitLab project webhook manually:

| Field | Value |
| --- | --- |
| **URL** | `{webhook_base}/api/v1/webhooks/gitlab/{integration_id}` (shown after create, or in edit dialog) |
| **Secret token / Signing token** | Value entered in the repository dialog |
| **Merge request events** | Enabled |
| **Comments** | Enabled (for analytics) |

PAT integrations do **not** use the **Team → Git Connections** OAuth flow.

---

## Local development

| Concern | Guidance |
| --- | --- |
| **OAuth redirect** | `COGITO_REVIEW_PUBLIC_API_URL=http://localhost:8000` often works for browser OAuth on the same machine |
| **GitLab.com webhooks** | Use ngrok (or similar): `COGITO_REVIEW_PUBLIC_API_URL=https://abc123.ngrok-free.app` |
| **Self-hosted GitLab** | If GitLab can reach your API hostname directly, explicit `PUBLIC_API_URL` may be optional |
| **Docker Compose** | Pass env vars to **api** and **worker**; use `make dev` so code changes sync to containers |

Check webhook readiness in the UI or via `GET /api/v1/gitlab/oauth/webhook-provision-status`.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| **405 / 404 on Connect with GitLab** | API missing GitLab OAuth routes or stale container | Restart API; ensure latest image/code; use `make dev` for sync |
| **OAuth redirect mismatch** | Redirect URI on GitLab ≠ Cogito Review | Copy URI from Connect GitLab dialog; re-save GitLab application |
| **Webhook provision failed (localhost)** | GitLab.com cannot reach URL | Set `COGITO_REVIEW_PUBLIC_API_URL` to public HTTPS tunnel |
| **403 on webhook create** | Insufficient GitLab role | Use Maintainer/Owner on the project |
| **Review fails: missing credentials** | Worker cannot decrypt secrets | Set same `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` on API and worker |
| **401 on GitLab API in agent** | Expired OAuth token or wrong auth header | Reconnect OAuth; rebuild agent image if on old CI client code |

---

## Analytics events

The same project webhook URL ingests review and analytics events. Ensure **Comments** (note events) are enabled on the webhook for threaded feedback metrics.

---

## Checklist

**Platform operator**

- [ ] `COGITO_REVIEW_FRONTEND_URL` set on API and worker
- [ ] `COGITO_REVIEW_PUBLIC_API_URL` set for GitLab.com or when API uses internal hostname
- [ ] `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` identical on API and worker
- [ ] API restarted after env changes

**Team admin (OAuth path)**

- [ ] Confidential OAuth app on GitLab with correct redirect URI and scopes
- [ ] **Team → Git Connections → Connect GitLab** completed
- [ ] **Settings → Repositories → GitLab OAuth** — project added; webhook auto-provisioned
- [ ] Test merge request triggers a review

**Team admin (PAT path)**

- [ ] **Settings → Repositories → GitLab → Personal access token** — repo + PAT + signing token
- [ ] Manual project webhook configured with matching URL and secret
- [ ] Test merge request triggers a review
