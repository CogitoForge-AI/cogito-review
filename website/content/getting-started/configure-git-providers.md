---
title: Configure Git providers
order: 2
---

# Configure Git providers

Git providers encapsulate source-control-platform-specific behavior such as webhook validation, PR or MR metadata fetches, workspace preparation, blob URLs, and review comment publishing.

## Supported providers

<div class="logo-grid">
<div class="logo-card"><img src="/images/logos/git/github.svg" alt="" /><span>GitHub</span></div>
<div class="logo-card"><img src="/images/logos/git/gitlab.svg" alt="" /><span>GitLab</span></div>
<div class="logo-card"><img src="/images/logos/git/azure-devops.svg" alt="" /><span>Azure DevOps</span></div>
<div class="logo-card"><img src="/images/logos/git/bitbucket.svg" alt="" /><span>Bitbucket Cloud</span></div>
<div class="logo-card"><img src="/images/logos/git/bitbucket.svg" alt="" /><span>Bitbucket Data Center</span></div>
</div>

Provider selection is stored on each repository integration.

<figure class="figure-shot">
<img src="/images/screenshots/git-providers.png" alt="Repository integrations settings with Git provider picker" />
<figcaption>Settings → Repositories: choose a Git provider, assign a team, and configure webhook credentials.</figcaption>
</figure>

## What each integration must provide

Every repository integration combines:

- repository identity
- provider selection
- provider credentials (via a team Git connection or inline PAT setup)
- webhook verification secret or credential pair (auto-provisioned for some flows)
- owning team
- optional repository-level LLM override

The backend uses this record to validate webhooks and prepare review jobs. The agent uses the resolved provider configuration to fetch metadata, prepare the workspace, and publish comments.

## Git Connection (team-level credentials)

Before adding repositories, connect Git providers at the team level under **Team → Git Connections**:

| Provider | Team connection method | PAT / alternate auth |
| --- | --- | --- |
| **GitHub.com** | GitHub App install only | PAT when **adding a repository** (see below) |
| **GitLab** | OAuth only | PAT when **adding a repository** (see below) |
| **Azure DevOps** | Microsoft Entra OAuth only | PAT when **adding a repository** (see below) |
| **Bitbucket Cloud** | OAuth only | App Password when **adding a repository** (see below) |

- **GitHub App** requires server configuration — see [GitHub App setup](../deployment/github-app-setup.md).
- **GitLab OAuth** requires each team to register an OAuth application on their GitLab instance — see [GitLab integration](../deployment/gitlab-integration.md).
- **Azure DevOps OAuth** requires each team to register a Microsoft Entra application — see [Azure DevOps integration](../deployment/azure-devops-integration.md).
- **Bitbucket OAuth** requires each team to register an OAuth consumer in their Bitbucket workspace — see [Bitbucket Cloud integration](../deployment/bitbucket-integration.md).

## Common configuration flow

1. Create or choose the team that owns the repository integration.
2. Connect the Git provider under **Team → Git Connections** (GitHub App, GitLab OAuth, Azure DevOps OAuth, or Bitbucket OAuth).
3. Add the repository integration in **Settings → Repositories** — choose the OAuth tab or **Personal access token** / **App Password** where applicable.
4. Use **Test connection** to verify API access to the selected repository.
5. Configure webhook credentials when prompted (automatic for GitHub App and GitLab OAuth; manual secret for PAT flows).
6. Open or update a PR or MR to verify review ingestion.

## Credential validation at setup

When you create or update a repository integration, Cogito Review validates the Git provider credentials before saving. Invalid, expired, revoked, or under-scoped tokens are rejected with an actionable error message.

You can also run **Test connection** in the repository dialog without saving unrelated fields. Catch-all integrations (empty repository name) validate authentication only; repository-specific checks are skipped.

Minimum API permissions expected by provider:

| Provider | Auth path | Minimum permissions |
| --- | --- | --- |
| GitHub | GitHub App (team connection + repo picker) | App repo permissions: Contents (read), Pull requests (read/write), Checks (read), Metadata (read) |
| GitHub | PAT (add repository tab) | `repo` scope for the target repository; webhook secret per repo |
| GitLab | OAuth (team connection + repo picker) | Scopes `api`, `read_repository`, `read_user`; Maintainer/Owner to auto-create project webhook |
| GitLab | PAT (add repository tab) | `api` or `read_api`; read project/MR metadata and pipeline/commit status; create MR notes |
| Azure DevOps | Entra OAuth (team connection + repo picker) | Azure DevOps API delegated permissions (Code read/write, Project read); permission to create Service Hooks |
| Azure DevOps | PAT (add repository tab) | Code (read & write); Project (read); manual Service Hook Basic auth |
| Bitbucket Cloud | OAuth (team connection + repo picker) | Consumer permissions: `repository`, `pullrequest`, `pullrequest:write`, `webhook`, `account`; `pipeline` recommended for CI |
| Bitbucket Cloud | App Password (add repository tab) | Repository read; pull request read/write; webhook admin for manual hooks |
| Bitbucket Data Center | HTTP access token | Read repositories and pull requests; read build status; write PR comments |

Webhook secrets are not live-tested during credential validation; only API token/PAT viability is checked.

## Provider-specific notes

### GitHub

**Team → Git Connections** supports **GitHub App only**. When adding a repository, choose a tab:

| Tab | Setup | Webhook |
| --- | --- | --- |
| **GitHub App** | Pick the team App connection and repository | `/api/v1/webhooks/github/app` (global App webhook) |
| **Personal access token** | Enter `owner/repo`, PAT, and webhook secret | `/api/v1/webhooks/github/{integration_id}` per repository |

- Review events: `pull_request` (open, reopen, synchronize).
- Analytics: `pull_request_review_comment` (thread replies `Helpful` / `Not Helpful`).
- Per-repo webhook secret: required for PAT; not required for GitHub App.

See [GitHub App setup](../deployment/github-app-setup.md).

### GitLab

**Team → Git Connections** supports **OAuth only**. When adding a repository, choose a tab:

| Tab | Setup | Webhook |
| --- | --- | --- |
| **GitLab OAuth** | Pick OAuth connection and project | Auto-provisioned at `/api/v1/webhooks/gitlab/{integration_id}` |
| **Personal access token** | Enter `group/project`, PAT, and signing token | Manual project webhook at `/api/v1/webhooks/gitlab/{integration_id}` |

- Verification: token-style or signed webhook verification
- Review events: merge request events that represent code changes
- Analytics: comment / note events on the same project webhook
- Behavior note: draft or work-in-progress merge requests are skipped
- GitLab.com: requires a public HTTPS API URL for webhook auto-provision (`COGITO_REVIEW_PUBLIC_API_URL`)

See [GitLab integration](../deployment/gitlab-integration.md) for OAuth app registration, env vars, and troubleshooting.

### Azure DevOps

**Team → Git Connections** supports **Microsoft Entra OAuth only**. When adding a repository, choose a tab:

| Tab | Setup | Webhook |
| --- | --- | --- |
| **Azure DevOps OAuth** | Pick OAuth connection and repository | Service Hooks auto-provisioned at `/api/v1/webhooks/azure-devops/{integration_id}` |
| **Personal access token** | Enter org, `org/project/repo`, PAT, webhook username/password | Manual Service Hooks at `/api/v1/webhooks/azure-devops/{integration_id}` |

- Verification: Basic authentication on Service Hook POST (username/password pair)
- Review events: `git.pullrequest.created`, `git.pullrequest.updated`
- Analytics: `git.pullrequest.commented.on` (included in OAuth auto-provision)
- CI integration in the agent falls back to no-op for Azure DevOps

See [Azure DevOps integration](../deployment/azure-devops-integration.md) for Entra app registration, env vars, and troubleshooting.

### Bitbucket Cloud

**Team → Git Connections** supports **OAuth only**. When adding a repository, choose a tab:

| Tab | Setup | Webhook |
| --- | --- | --- |
| **Bitbucket OAuth** | Pick OAuth connection and repository | Auto-provisioned at `/api/v1/webhooks/bitbucket/{integration_id}` |
| **App Password** | Enter `workspace/repo`, App Password, and webhook secret | Manual repository webhook at `/api/v1/webhooks/bitbucket/{integration_id}` |

- **Workspace slug:** enter the Bitbucket workspace slug on the OAuth connection (for example `acme-corp`), not a full URL.
- OAuth callback: `{PUBLIC_API_URL}/api/v1/bitbucket/oauth/callback` (shown in the Connect Bitbucket dialog).
- Verification: HMAC signatures on repository webhooks.
- Review events: `pullrequest:created`, `pullrequest:updated`.
- Analytics: `pullrequest:comment_created` (thread replies `Helpful` / `Not Helpful` on AI inline comments).
- Comment support: inline and summary comments through Bitbucket pull request APIs.
- After changing OAuth consumer permissions on Bitbucket, disconnect and reconnect the team connection.

See [Bitbucket Cloud integration](../deployment/bitbucket-integration.md) for OAuth consumer setup, scopes, local dev with ngrok, and troubleshooting.

### Bitbucket Data Center

- Webhook endpoint: `/api/v1/webhooks/bitbucket-dc`
- Verification: shared Basic-auth-style credential pair
- Credential note: provider API access uses base URL plus bearer token
- Review events: pull request open, reopen, and source-ref update

## How provider execution works

Despite different APIs, the execution model is consistent:

1. the backend validates and normalizes the webhook
2. the worker creates a review execution request
3. the agent fetches PR or MR metadata
4. the provider reuses a local mirror and creates a per-review worktree
5. review findings are published back through the provider API

This keeps review behavior consistent while still allowing provider-specific authentication and comment-publishing logic.

## Analytics events

The same webhook endpoint can also ingest review analytics events, but some providers need extra event subscriptions beyond the minimum review-trigger events.

Examples:

- GitHub: `pull_request`, `pull_request_review_comment`
- GitLab: merge request events plus comments (note hook)
- Bitbucket Cloud: `pullrequest:created`, `pullrequest:updated`, `pullrequest:comment_created` (OAuth auto-provision includes all three)
- Bitbucket Data Center: open, reopen, merged, and comment events
- Azure DevOps: pull request created, updated, and commented events

## Operational advice

- Keep webhook secrets and provider tokens separate from user-facing configuration docs.
- Test with one repository first before creating a catch-all integration.
- Remember that repository integrations belong to teams, and review visibility follows team ownership.
- Prefer exact repository matches over catch-all rules when you need different credentials or model overrides.
- Set `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY` consistently on API and worker so review jobs can read OAuth and PAT credentials.
