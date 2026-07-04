---
title: GitHub App setup
order: 3
---

# GitHub App setup

Cogito Review is **self-hosted**. Each deployment can connect to GitHub.com through either:

- **GitHub App** — you create and own an App in your GitHub org or account (recommended for organizations)
- **Personal access token (PAT)** — team admin enters a PAT; no GitHub App server configuration required

This guide covers **GitHub App** setup. For PAT-based repositories, use **Settings → Repositories → Add → GitHub → Personal access token** (creates a PAT team connection inline); configure a webhook on each repository with the secret from the dialog.

GitHub App and PAT repository integrations can coexist on the same team.

This guide covers App creation, server configuration, team installation, repository setup, analytics feedback, and common pitfalls.

## How it fits together

```text
┌─────────────────────┐     creates once      ┌──────────────────────┐
│ Platform operator   │ ────────────────────► │ GitHub App (yours)   │
│ (your infra team)   │                       │ on github.com        │
└─────────┬───────────┘                       └──────────┬───────────┘
          │ configures COGITO_REVIEW_GITHUB_APP_*         │
          ▼                                                │ install
┌─────────────────────┐                                    │
│ Cogito Review       │ ◄──────── webhooks / API ──────────┤
│ (API + worker)      │                                    │
└─────────┬───────────┘                                    │
          │                                                │
          ▼                                                ▼
┌─────────────────────┐                       ┌──────────────────────┐
│ Team admin          │ ── Install App ─────► │ GitHub org / user    │
│ (product UI)        │    (per team)         │ + selected repos     │
└─────────────────────┘                       └──────────────────────┘
```

| Role | What they do | Needs GitHub App private key? |
| --- | --- | --- |
| **Platform operator** | Create GitHub App, set webhook/Setup URL, configure server env vars, restart API/worker | Yes (server env only) |
| **Team admin** | **Team → Git Connections → Connect GitHub → Install GitHub App**, then add repo integrations | No |
| **Developer** | Reply `Helpful` / `Not Helpful` on AI comment threads for analytics | No |

Migration `024` revoked legacy GitHub PAT connections created before GitHub App support. Teams that relied on PAT must reconnect via **Team → Git Connections**.

---

## Prerequisites

Before creating the App, decide:

1. **Where the App lives**
   - **Organization App (recommended):** [Org → Settings → Developer settings → GitHub Apps](https://github.com/organizations/YOUR_ORG/settings/apps) — requires org owner or a custom role with GitHub App management.
   - **User App:** [Settings → Developer settings → GitHub Apps](https://github.com/settings/apps) — installs only on repos you own; less common for company deployments.

2. **Public URLs GitHub must reach**
   - **Webhook URL** — GitHub servers POST events here (must be internet-reachable in production).
   - **Setup URL** — browser redirect after a team admin installs the App (must reach your API from the admin’s browser).

   Replace `{backend}` with your API base URL (no trailing slash), for example:
   - Production: `https://review.example.com`
   - Local dev: `http://localhost:8000` (Setup URL only; webhook needs a tunnel — see [Local development](#local-development))

3. **Frontend URL** — set `COGITO_REVIEW_FRONTEND_URL` so install flow redirects back to **Team → Git Connections** (for example `https://review.example.com` or `http://localhost:5173`).

---

## Step 1 — Create the GitHub App

### Open the creation form

- **Organization:** `https://github.com/organizations/{org}/settings/apps/new`
- **Personal account:** `https://github.com/settings/apps/new`

### General

| Field | Value | Notes |
| --- | --- | --- |
| **GitHub App name** | e.g. `Acme Code Review` | Must be unique on GitHub.com; becomes part of the install URL slug |
| **Description** | Optional | Shown to users during install |
| **Homepage URL** | Your product or docs URL | e.g. `https://review.example.com` |
| **Callback URL** | Leave empty or same as Homepage | Not used for install flow (Setup URL is used instead) |

### Identifying and authorizing users

Not required for Cogito Review’s current GitHub.com flow. You can leave user authorization disabled.

### Post installation

| Field | Value |
| --- | --- |
| **Setup URL** | `{backend}/api/v1/github/app/callback` |
| **Redirect on update** | Enable (**Setup on update**) |

After install, GitHub redirects the admin’s browser to Setup URL with `installation_id` and `state`. Cogito Review saves the team connection and redirects to the frontend.

If Setup URL is **missing or wrong**, the admin stays on github.com and **no connection appears** in Cogito Review (even though the App is installed on GitHub).

### Webhook

| Field | Value |
| --- | --- |
| **Active** | Enabled |
| **Webhook URL** | `{backend}/api/v1/webhooks/github/app` |
| **Webhook secret** | Generate a strong secret; copy into `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET` |

GitHub sends all App events to this single URL. Per-repository webhooks are **not** used for GitHub App connections.

### Repository permissions

| Permission | Access | Why |
| --- | --- | --- |
| **Contents** | Read | Clone/fetch repository content for reviews |
| **Pull requests** | Read and write | Read PR metadata; post review comments |
| **Checks** | Read | Optional CI/check context |
| **Metadata** | Read | Required baseline repository access |

Do **not** grant more than needed (administration, secrets, etc.) unless you have a separate reason.

### Subscribe to events

Enable **all** of the following on the GitHub App:

| Event | Purpose |
| --- | --- |
| `pull_request` | Trigger reviews on open / sync / reopen |
| `pull_request_review_comment` | Analytics: `Helpful` / `Not Helpful` replies on AI inline comment threads |
| `installation` | Track App install / uninstall lifecycle |
| `installation_repositories` | Track repository add/remove on an installation |

Missing `pull_request_review_comment` means **feedback on findings never updates** in the review detail UI.

### Where can this GitHub App be installed?

- **Any account** — if you want customers to install on their own orgs.
- **Only on this account** — if the App is strictly for your org.

For internal use, “Only on this account” reduces accidental broad installs.

### Create the App

Click **Create GitHub App**.

---

## Step 2 — Collect credentials

On the App settings page, note:

| Credential | Where | Maps to env var |
| --- | --- | --- |
| **App ID** | About section (numeric) | `COGITO_REVIEW_GITHUB_APP_ID` |
| **Client ID** | About section | Not used by Cogito Review server today |
| **App slug** | URL path `/apps/{slug}` | `COGITO_REVIEW_GITHUB_APP_SLUG` |
| **Webhook secret** | Webhook section | `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET` |

### Private key (required)

1. In **Private keys**, click **Generate a private key**.
2. GitHub downloads a `.pem` file **once**.
3. Store it in a secrets manager or secure path — **never commit** to git.

The file is PEM-encoded RSA (standard `.pem` download from GitHub — not an SSH `OPENSSH` key).

---

## Step 3 — Configure the server

Set these on **API and worker** (both need GitHub App config for token minting and webhooks):

| Variable | Description |
| --- | --- |
| `COGITO_REVIEW_GITHUB_APP_ID` | Numeric App ID |
| `COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY` | PEM private key (see formats below) |
| `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET` | Webhook secret from GitHub |
| `COGITO_REVIEW_GITHUB_APP_SLUG` | App slug from the App URL |
| `COGITO_REVIEW_FRONTEND_URL` | Frontend origin for post-install redirect |

Also ensure `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` is set (encrypts team connection metadata in Postgres).

### Private key formats

The backend accepts either inline PEM (with `\n` escapes) or base64-encoded PEM:

```bash
# Option A: base64 (recommended for Docker / Kubernetes)
COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY="$(base64 < /secure/path/your-app.pem | tr -d '\n')"

# Option B: inline in .env (paste full PEM; escape each newline as \n)
COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY="<contents of your-app.pem with \\n between lines>"
```

### Docker Compose example

```bash
COGITO_REVIEW_GITHUB_APP_ID=123456
COGITO_REVIEW_GITHUB_APP_SLUG=acme-code-review
COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET=your-webhook-secret
COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY="<base64-or-pem>"
COGITO_REVIEW_FRONTEND_URL=https://review.example.com
```

Pass the same variables to **api** and **worker** services, then restart:

```bash
docker compose up -d --force-recreate api worker
```

### Kubernetes

Store credentials in a `Secret`; inject as env vars on API and worker Deployments. See [Kubernetes deployment](kubernetes.md).

### Verify configuration

```bash
curl -s https://review.example.com/api/v1/github/app/status
# {"configured":true,"slug":"acme-code-review"}
```

If `configured` is `false`, one or more `COGITO_REVIEW_GITHUB_APP_*` values are missing or the API was not restarted.

---

## Step 4 — Team admin installs the App

After server configuration:

1. Sign in to Cogito Review as a team admin with **git_connection.manage**.
2. Open **Team → Git Connections → Connect provider → GitHub**.
3. Click **Install GitHub App**.
4. On GitHub, choose the org/account and repositories (all or selected).
5. Complete install.

**Expected result:** redirect back to Cogito Review with a toast **GitHub App connected**, and a row in Git Connections (`auth_type: App`, account name shown).

### If install completes on GitHub but no connection appears

Cogito Review also supports **finish-install sync** when Setup URL redirect fails:

- Return to the **Team → Git Connections** browser tab after installing on GitHub (same team that started install).
- The UI calls `POST /teams/{id}/git-connections/github/finish-install` to link the new installation.

Still fix Setup URL for a smooth experience.

---

## Step 5 — Add repository integrations

1. **Settings → Repositories** (or **Team → Add repository**).
2. Choose **GitHub** and the team’s GitHub App connection.
3. Pick a repository from the installation (repo picker uses GitHub App API).
4. Save.

**Webhook secret per repo:** not required — the App webhook secret is used globally at `/api/v1/webhooks/github/app`.

---

## Step 6 — Verify reviews and analytics

### Reviews

1. Open or update a pull request on a connected repository.
2. Confirm a review job is enqueued (worker logs, **Reviews** UI).
3. Confirm AI comments appear on the PR.

### Helpful / Not Helpful feedback

Developers rate AI **inline** comments by replying on the **same thread** with exactly:

- `Helpful`
- `Not Helpful`

(case-insensitive; trailing `.` `!` `?` allowed)

This requires the `pull_request_review_comment` webhook event. Feedback appears on **Review detail → Findings** as `helpful` / `not_helpful`.

Not counted: emoji reactions, top-level PR comments, edited multi-line replies, or replies on summary comments without a proper thread link.

---

## Local development

GitHub cannot POST webhooks to `localhost`. Typical setup:

| Concern | Approach |
| --- | --- |
| **Setup URL** | `http://localhost:8000/api/v1/github/app/callback` works (browser redirect) |
| **Webhook URL** | Use [ngrok](https://ngrok.com/) or similar: `https://abc123.ngrok.io/api/v1/webhooks/github/app` |
| **Frontend** | `COGITO_REVIEW_FRONTEND_URL=http://localhost:5173` |

Update the GitHub App webhook URL whenever the tunnel URL changes.

Ensure Docker Compose passes `COGITO_REVIEW_GITHUB_APP_*` into **api** and **worker** (not only `.env` on the host).

---

## Security notes

- **Private key** — deployment secret only; never stored in PostgreSQL; never in frontend; never in git.
- **Webhook secret** — verifies inbound payloads (`X-Hub-Signature-256`); different from the private key.
- **Installation tokens** — short-lived (~1 hour); minted at runtime; not configured manually.
- **Rotation** — generate a new private key in GitHub App settings, update env, rolling-restart API/worker; revoke old key in GitHub when done.
- **Scope** — install the App only on repositories that need review; use “Selected repositories” when possible.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| **Connect GitHub** button disabled | `COGITO_REVIEW_GITHUB_APP_*` not set or API not restarted | Set all four vars; recreate api/worker; check `/github/app/status` |
| Stuck on github.com after install | Setup URL missing/wrong | Set `{backend}/api/v1/github/app/callback`; re-save App settings |
| No connection in list | Callback never ran | Fix Setup URL; or return to Git Connections tab to trigger finish-install |
| Repo picker empty | App not installed on those repos, or wrong connection | Re-install App with repo access; pick active App connection |
| Reviews not triggered | Webhook URL unreachable or wrong secret | Fix public webhook URL; match `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET` |
| 401 on webhook | Webhook secret mismatch | Regenerate secret in GitHub and env together |
| Reviews 401/403 | App ID ≠ private key, or installation revoked | Verify credentials; reinstall App on GitHub |
| Helpful not on finding | Missing `pull_request_review_comment` event, or reply not on AI thread | Enable event on App; reply exactly `Helpful` on inline thread |
| Migration from PAT | Old PAT connection revoked | Install GitHub App; reconnect repositories |

### Useful checks

```bash
# App configured?
curl -s "$BACKEND/api/v1/github/app/status"

# Recent webhook deliveries (GitHub UI)
# App → Advanced → Recent Deliveries — expect 202 for pull_request / pull_request_review_comment
```

---

## Checklist

**Platform operator**

- [ ] GitHub App created under your org (or account)
- [ ] Setup URL = `{backend}/api/v1/github/app/callback`
- [ ] Webhook URL = `{backend}/api/v1/webhooks/github/app`
- [ ] Events: `pull_request`, `pull_request_review_comment`, `installation`, `installation_repositories`
- [ ] Permissions: Contents (read), Pull requests (read/write), Checks (read), Metadata (read)
- [ ] Private key generated and stored securely
- [ ] All `COGITO_REVIEW_GITHUB_APP_*` + `COGITO_REVIEW_FRONTEND_URL` set on API and worker
- [ ] API restarted; `/github/app/status` returns `configured: true`

**Team admin**

- [ ] **Team → Git Connections → Install GitHub App**
- [ ] Connection visible with correct GitHub account/org
- [ ] Repository integration added for target repos
- [ ] Test PR triggers review

**Optional — analytics**

- [ ] Developer replied `Helpful` on an AI inline comment thread
- [ ] Review detail finding shows feedback state

---

## Related docs

- [Configure Git providers](../getting-started/configure-git-providers.md) — multi-provider overview
- [Docker deployment](docker.md) — Compose env and topology
- [Kubernetes deployment](kubernetes.md) — secrets and ingress for webhook URL
