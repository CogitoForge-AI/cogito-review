---
title: Azure DevOps integration
order: 5
---

# Azure DevOps integration

Cogito Review connects to **Azure DevOps Services** (cloud) using the same two-layer model as GitHub and GitLab:

| Layer | Azure DevOps method | Where in the UI |
| --- | --- | --- |
| **Team Git connection** | Microsoft Entra ID OAuth only | **Team → Git Connections → Connect Azure DevOps** |
| **Repository integration** | OAuth (recommended) or personal access token (PAT) | **Settings → Repositories → Add → Azure DevOps** |

OAuth and PAT repository integrations can coexist on the same team (separate connections per method and organization).

Unlike GitHub App (one App per deployment, created by the platform operator), **each team admin registers a Microsoft Entra application** in their tenant and enters Application (client) ID, client secret, and tenant ID in the product UI. No Entra credentials are stored in server environment variables today.

> **Note:** Cogito Review uses **Microsoft Entra ID** (Azure AD) OAuth, not the legacy Azure DevOps OAuth flow (`app.vssps.visualstudio.com/oauth2/*`), which Microsoft is deprecating. A future release may add a **platform-wide Entra app** (Option A) so team admins only enter their organization name.

**Out of scope:** Azure DevOps Server (on-premises). Use PAT-based repository setup only if you self-host Azure DevOps Server and can reach the API from Cogito Review.

## How it fits together

```text
┌─────────────────────┐     registers Entra app   ┌──────────────────────┐
│ Team admin          │ ────────────────────────► │ Microsoft Entra ID   │
│ (product UI)        │                           │ + Azure DevOps org   │
└─────────┬───────────┘                           └──────────┬───────────┘
          │ Connect Azure DevOps (OAuth)                       │
          ▼                                                    │
┌─────────────────────┐                                        │
│ Cogito Review       │ ◄──────── OAuth + REST + webhooks ───┤
│ (API + worker)      │                                        │
└─────────┬───────────┘                                        │
          │                                                    │
          ▼                                                    ▼
┌─────────────────────┐                          ┌──────────────────────┐
│ Add repository      │ ── OAuth or PAT tab ───► │ Azure DevOps project │
│ (Settings UI)       │                          │ + Service Hooks      │
└─────────────────────┘                          └──────────────────────┘
```

| Role | What they do | Needs Entra app secret in server env? |
| --- | --- | --- |
| **Platform operator** | Set `COGITO_REVIEW_PUBLIC_API_URL`, `COGITO_REVIEW_FRONTEND_URL`, encryption key; ensure API is reachable for OAuth callback and Service Hooks | No Entra app credentials |
| **Team admin** | Create Entra app registration, connect under **Git Connections**, add repositories | No (credentials stored encrypted per connection) |
| **Developer** | Open or update pull requests to trigger reviews | No |

---

## Prerequisites

1. **Azure DevOps organization** (for example `contoso` at `https://dev.azure.com/contoso`).
2. **Microsoft Entra ID** permission to register an application (or ask a tenant admin for admin consent).
3. **Cogito Review API URL** reachable from browsers (OAuth redirect) and from Azure DevOps (Service Hooks).
4. **`COGITO_REVIEW_FRONTEND_URL`** — redirect target after OAuth (`https://review.example.com` or `http://localhost:5173` in dev).
5. **`COGITO_REVIEW_PUBLIC_API_URL`** (recommended in production):
   - OAuth redirect URI host Microsoft redirects to after authorization.
   - Service Hook URL host Azure DevOps uses (`/api/v1/webhooks/azure-devops/{integration_id}`).
6. **`COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`** on API and worker — encrypts OAuth tokens and PATs at rest.

For local development, set `COGITO_REVIEW_PUBLIC_API_URL` to an HTTPS tunnel (for example ngrok) forwarding to port `8000` if Azure DevOps must reach webhooks from the cloud.

Apply database migration **`026_ado_service_hook_ids.sql`** before using OAuth auto-provision (stores Service Hook subscription IDs for cleanup).

---

## Step 1 — Platform operator: server configuration

Set on **API and worker**:

| Variable | Purpose |
| --- | --- |
| `COGITO_REVIEW_FRONTEND_URL` | Browser redirect after OAuth callback |
| `COGITO_REVIEW_PUBLIC_API_URL` | Public API origin for OAuth callback + Service Hooks |
| `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` | Encrypt connection secrets (OAuth refresh tokens, PATs) |

OAuth redirect URI format:

```text
{COGITO_REVIEW_PUBLIC_API_URL or derived host}/api/v1/ado/oauth/callback
```

The UI shows the exact value under **Connect Azure DevOps** (from `GET /api/v1/ado/oauth/redirect-uri`).

Restart API and worker after changing these variables.

---

## Step 2 — Team admin: Entra app registration

Register an application in **Microsoft Entra ID** (Azure portal → **App registrations → New registration**):

| Field | Value |
| --- | --- |
| **Name** | e.g. `Cogito Review` |
| **Supported account types** | Accounts in your organizational directory (single tenant) or multitenant, per your policy |
| **Redirect URI** | Web → exact URI from the Connect Azure DevOps dialog |

After registration:

1. Copy **Application (client) ID** and **Directory (tenant) ID**.
2. Under **Certificates & secrets**, create a **client secret** and copy the value.
3. Under **API permissions**, add **Azure DevOps** delegated permissions, for example:
   - **Code** — Read & write (post PR comments)
   - **Project and team** — Read (list projects/repos, create Service Hooks)
   - **User profile** — Read (optional; used for `external_account_id`)
4. Grant **admin consent** if your tenant requires it.

OAuth scope used by Cogito Review:

```text
499b84ac-1321-427f-aa17-267ca6975798/.default offline_access
```

(`499b84ac-1321-427f-aa17-267ca6975798` is the Azure DevOps resource ID.)

---

## Step 3 — Team admin: connect Azure DevOps (OAuth)

1. Sign in as a team admin with **`git_connection.manage`**.
2. Open **Team → Git Connections → Connect provider → Azure DevOps**.
3. Enter:
   - **Azure DevOps organization** (slug from `dev.azure.com/{organization}`, e.g. `contoso`)
   - **Entra tenant ID**
   - **Application (client) ID**
   - **Client secret**
4. Click **Connect with Microsoft** and complete sign-in/consent.

**Expected result:** redirect back to **Team → Git Connections** with toast **Azure DevOps connected**; connection row shows `OAuth` and your Microsoft UPN. `instance_url` on the connection stores the organization name (one active OAuth connection per org per team).

Token refresh is handled automatically; the worker reads encrypted credentials from `git_provider_connections`.

---

## Step 4 — Team admin: add a repository

Open **Settings → Repositories → Add repository → Azure DevOps**.

### Option A — Azure DevOps OAuth (recommended)

1. Select tab **Azure DevOps OAuth**.
2. Choose the team OAuth connection for the target organization.
3. Pick a repository from the list (`{org}/{project}/{repo}`).
4. Submit — Cogito Review validates credentials and **creates Azure DevOps Service Hook subscriptions** automatically.

Webhook URL pattern:

```text
{webhook_base}/api/v1/webhooks/azure-devops/{integration_id}
```

Events provisioned:

- `git.pullrequest.created`
- `git.pullrequest.updated`
- `git.pullrequest.commented.on` (analytics)

Basic authentication credentials for the Service Hook are generated by Cogito Review and stored on the repository integration. No manual webhook username/password is required in the UI for OAuth integrations.

Requirements:

- Permission to create **Service Hook subscriptions** on the Azure DevOps project (often **Project Administrator** or org-level hook permissions).
- `COGITO_REVIEW_PUBLIC_API_URL` must be reachable from Azure DevOps if hooks are delivered from the cloud.

### Option B — Personal access token

1. Select tab **Personal access token**.
2. Enter **Azure DevOps organization** (e.g. `contoso`).
3. Enter **org/project/repo** (e.g. `contoso/engineering/web-app`).
4. Enter an Azure DevOps PAT with **Code (read & write)** and **Project (read)** scopes.
5. Enter **webhook username** and **webhook password** for Service Hook Basic authentication.
6. Submit — Cogito Review creates or reuses a PAT team connection for that organization.

Configure Service Hooks manually in Azure DevOps (**Project settings → Service hooks**):

| Field | Value |
| --- | --- |
| **Event** | Pull request created, updated; optionally pull request commented on |
| **Action** | Web Hooks |
| **URL** | `{webhook_base}/api/v1/webhooks/azure-devops/{integration_id}` |
| **Basic authentication** | Username and password from the repository dialog |

PAT integrations do **not** use the **Team → Git Connections** OAuth flow.

---

## Local development

| Concern | Guidance |
| --- | --- |
| **OAuth redirect** | `COGITO_REVIEW_PUBLIC_API_URL=http://localhost:8000` often works for browser OAuth on the same machine |
| **Service Hooks** | Use ngrok (or similar): `COGITO_REVIEW_PUBLIC_API_URL=https://abc123.ngrok-free.app` |
| **Docker Compose** | Pass env vars to **api** and **worker**; run `make migrate` for migration `026` |
| **Webhook readiness** | `GET /api/v1/ado/oauth/webhook-provision-status` |

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| **Redirect URI mismatch** | Entra redirect URI ≠ Cogito Review | Copy URI from Connect Azure DevOps dialog; re-save app registration |
| **Admin consent required** | Tenant policy blocks delegated permissions | Tenant admin grants consent for Azure DevOps API permissions |
| **Organization access failed** | Wrong org name or user lacks access | Verify org slug; ensure signed-in user is a member of the Azure DevOps organization |
| **Service Hook provision failed (403)** | Insufficient Azure DevOps permissions | Use Project Administrator or grant Service Hook creation rights |
| **Service Hook unreachable** | Azure DevOps cannot POST to webhook URL | Set `COGITO_REVIEW_PUBLIC_API_URL` to public HTTPS URL |
| **Review fails: missing credentials** | Worker cannot decrypt secrets | Set same `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` on API and worker |
| **401 on Azure DevOps API** | Expired OAuth token | Reconnect under **Git Connections**; check refresh token still valid |

---

## Analytics events

OAuth auto-provision includes `git.pullrequest.commented.on` for analytics. PAT manual Service Hooks must enable the same event if you use review analytics.

---

## Checklist

**Platform operator**

- [ ] Migration `026_ado_service_hook_ids.sql` applied
- [ ] `COGITO_REVIEW_FRONTEND_URL` set on API and worker
- [ ] `COGITO_REVIEW_PUBLIC_API_URL` set when Azure DevOps must reach webhooks from the internet
- [ ] `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` identical on API and worker
- [ ] API restarted after env changes

**Team admin (OAuth path)**

- [ ] Entra app with correct redirect URI and Azure DevOps API permissions
- [ ] **Team → Git Connections → Connect Azure DevOps** completed
- [ ] **Settings → Repositories → Azure DevOps OAuth** — repo added; Service Hooks auto-provisioned
- [ ] Test pull request triggers a review

**Team admin (PAT path)**

- [ ] **Settings → Repositories → Azure DevOps → Personal access token** — org, repo, PAT, webhook credentials
- [ ] Manual Service Hooks configured with matching URL and Basic auth
- [ ] Test pull request triggers a review
