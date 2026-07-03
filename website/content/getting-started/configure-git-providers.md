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
- provider credentials
- webhook verification secret or credential pair
- owning team
- optional repository-level LLM override

The backend uses this record to validate webhooks and prepare review jobs. The agent uses the resolved provider configuration to fetch metadata, prepare the workspace, and publish comments.

## Common configuration flow

1. Create or choose the team that owns the repository integration.
2. Add the repository integration in **Settings -> Repositories**.
3. Enter provider credentials and the webhook secret material required by that provider.
4. Use **Test connection** (or save) to verify that the API token/PAT can authenticate and access the configured repository.
5. Configure the provider webhook to call the matching backend endpoint.
6. Open or update a PR or MR to verify review ingestion.

## Credential validation at setup

When you create or update a repository integration, Cogito Review validates the Git provider credentials before saving. Invalid, expired, revoked, or under-scoped tokens are rejected with an actionable error message.

You can also run **Test connection** in the repository dialog without saving unrelated fields. Catch-all integrations (empty repository name) validate authentication only; repository-specific checks are skipped.

Minimum API permissions expected by provider:

| Provider | Token / PAT | Minimum permissions |
|----------|-------------|---------------------|
| GitHub | PAT (classic or fine-grained) | Read repository and pull requests; read CI/check status; write pull request comments |
| GitLab | Personal access token | `read_api` or `api`; read project/MR metadata and pipeline/commit status; create MR notes |
| Azure DevOps | PAT | Code (read); Pull Request (read); access to the configured org/project/repo |
| Bitbucket Cloud | App password or token | Read repositories and pull requests; read build/status data; write PR comments |
| Bitbucket Data Center | HTTP access token | Read repositories and pull requests; read build status; write PR comments |

Webhook secrets are not live-tested during credential validation; only API token/PAT viability is checked.

## Provider-specific notes

### GitHub

- Webhook endpoint: `/api/v1/webhooks/github`
- Verification: HMAC SHA-256 via `X-Hub-Signature-256`
- Review events: PR open, reopen, and synchronize flows
- Comment support: inline review comments plus summary comments

### GitLab

- Webhook endpoint: `/api/v1/webhooks/gitlab`
- Verification: token-style or signed webhook verification
- Review events: merge request events that represent code changes
- Behavior note: draft or work-in-progress merge requests are skipped

### Azure DevOps

- Webhook endpoint: `/api/v1/webhooks/azure-devops`
- Verification: shared Basic-auth-style credential pair
- Credential note: provider API access uses a PAT
- Current caveat: CI support falls back to no-op in this codebase

### Bitbucket Cloud

- Webhook endpoint: `/api/v1/webhooks/bitbucket`
- Verification: HMAC signatures
- Review events: pull request create and update
- Comment support: inline and summary comments through Bitbucket APIs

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
- GitLab: merge request events plus comments
- Bitbucket Cloud: created, updated, fulfilled, and comment events
- Bitbucket Data Center: open, reopen, merged, and comment events
- Azure DevOps: pull request created, updated, and commented events

## Operational advice

- Keep webhook secrets and provider tokens separate from user-facing configuration docs.
- Test with one repository first before creating a catch-all integration.
- Remember that repository integrations belong to teams, and review visibility follows team ownership.
- Prefer exact repository matches over catch-all rules when you need different credentials or model overrides.
