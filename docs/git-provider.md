# Git Provider

## Purpose

Git providers abstract all source-control-platform-specific behavior required by the system.

The rest of the application should not need to know whether a review came from GitHub, GitLab, Azure DevOps, Bitbucket Cloud, or Bitbucket Data Center.

## Current provider interface responsibilities

Each Git provider implementation is responsible for:

- validating webhook signatures
- parsing webhook payloads into a normalized event
- building PR or MR URLs
- building blob URLs for findings
- fetching PR or MR metadata
- preparing the review workspace
- publishing summary comments
- publishing inline comments
- cleaning up the review workspace

Most provider implementations live in `shared/coreview_shared/git/`.

## Capability matrix

Provider connection and repository integration methods are defined in
`shared/coreview_shared/git/capabilities.py` and exposed through
`GET /api/v1/git-providers/capabilities`.

- **Git Connection** (`git_provider_connections.auth_type`): `app` or `oauth` only.
- **Repository integration** (`repo_integrations.credential_method`): `connection` (uses a team Git connection) or `pat` (token stored on the repo row).

PAT is a repository integration method, not a Git connection type.

## Supported providers

Current supported provider keys:

- `github`
- `gitlab`
- `azure-devops`
- `bitbucket`
- `bitbucket-dc`

Provider selection happens through `repo_integrations.git_provider`.

## Git Connection layer

Team-scoped Git API credentials are stored in `git_provider_connections`.

- Connection auth types: `app` (GitHub App today) or `oauth` (GitLab, Azure DevOps, Bitbucket Cloud).
- Repository integrations either reference a connection (`credential_method=connection`, `connection_id` set) or store a PAT on the repo (`credential_method=pat`, `encrypted_token` on `repo_integrations`).
- Runtime credential resolution (`resolve_git_credentials`) reads from the linked connection or the repo PAT token.
- Webhook secrets remain on `repo_integrations` because they are per-repository webhook endpoints.

Team admins manage connections through **Team → Git Connections** (`git_connection.manage` RBAC action). Members with `repo.create` can list repositories from an active connection when adding a repo integration with `credential_method=connection`.

Migration `027_pat_on_repo.sql` moves PAT tokens from `git_provider_connections` onto `repo_integrations` and restricts connection `auth_type` to `app` and `oauth`.

## Provider assembly

Provider construction is centralized in:

- `shared/coreview_shared/git/factory.py`
- `backend/app/providers/factory.py` (adds runtime provider)
- `agent/app/providers/factory.py` (agent env bootstrap)

The system builds a provider bundle from the resolved review runtime configuration.

## Shared design pattern

Despite provider-specific APIs, the current implementations follow a common pattern:

1. fetch provider metadata through the remote API
2. create or reuse a local git workspace through `GitWorkspace`
3. generate the diff locally from git data
4. run review logic against the normalized prepared review
5. publish comments back through the provider API

This pattern keeps review execution consistent across providers.

Workspace preparation and cleanup happen inside the agent runtime. Backend
runtime providers only launch the agent; they do not expose local Git execution
or prepare workspaces on behalf of Git providers.

## Workspace abstraction

The local git workflow is shared through a composed workspace package:

- `shared/coreview_shared/workspace/git_workspace.py`
- `shared/coreview_shared/workspace/git_mirror.py`
- `shared/coreview_shared/workspace/git_worktree.py`
- `shared/coreview_shared/workspace/lock.py`
- `shared/coreview_shared/workspace/diff_builder.py`

`GitWorkspace` is the high-level orchestration entry point used by Git providers.

It composes smaller infrastructure-oriented collaborators:

- `LocalGitExecutor`: runs Git commands locally inside the agent runtime
- `MirrorOperator`: manages bare mirror creation, fetch, and mirror recovery
- `WorktreeOperator`: manages per-review worktree creation, stale worktree pruning, and cleanup
- `WorkspaceLock`: serializes mirror and worktree mutations per repository
- `DiffBuilder`: generates unified diffs from the prepared local worktree

`GitWorkspace` coordinates:

- bare mirror reuse
- fetch and checkout
- per-review worktree creation
- diff generation
- cleanup

Those responsibilities are implemented through dedicated composed classes
rather than a single adapter-centric module or a cross-runtime command runner
abstraction.

## Webhook normalization

Provider-specific webhook payloads are normalized into a shared `WebhookEvent` shape.

Normalized fields include:

- event type
- action
- repository full name
- PR or MR number
- head SHA
- delivery id
- title
- PR or MR URL

This allows webhook routes to reuse a common review-enqueue flow after provider validation.

## Provider-specific notes

### GitHub

GitHub.com uses a **two-layer** model aligned with the product UI:

1. **Team Git connection** — GitHub App only (`auth_type=app`).
2. **Repository integration** — GitHub App (pick repos from the installation) or personal access token (`credential_method=pat` connection created inline when adding the repo).

**GitHub App (`auth_type=app`)** — recommended for organizations:

1. Platform operator creates the GitHub App and configures `COGITO_REVIEW_GITHUB_APP_*` on the server — see `website/content/deployment/github-app-setup.md`.
2. Team admin installs the app under **Team → Git Connections → Connect GitHub**.
3. Runtime mints installation access tokens from `installation_id`.
4. Webhooks: `/api/v1/webhooks/github/app` (App webhook secret; no per-repo secret).
5. Subscribe to `pull_request`, `pull_request_review_comment`, `installation`, `installation_repositories`.

**Personal access token (`credential_method=pat`)** — repository setup only:

1. Team admin adds a repository under **Settings → Repositories → GitHub → Personal access token**.
2. Cogito Review stores the PAT on `repo_integrations.encrypted_token` and validates access to the named repository.
3. Webhooks: `/api/v1/webhooks/github/{integration_id}` with per-integration webhook secret on each GitHub repository.
4. Enable `pull_request` and `pull_request_review_comment` on the repository webhook.

- webhook signature: HMAC SHA-256 (`X-Hub-Signature-256`) with App webhook secret or per-repo secret for PAT
- handled actions: `opened`, `synchronize`, `reopened`
- analytics feedback: threaded replies on AI inline comments via `pull_request_review_comment`
- supports inline review comments and issue-style summary comments

### GitLab

GitLab uses the same **two-layer** model as GitHub:

1. **Team Git connection** — OAuth only (`auth_type=oauth`). Cloud (`instance_url=""`) and self-hosted instances (including `http://` internal URLs) share the same flow.
2. **Repository integration** — GitLab OAuth (pick connection + project; webhooks auto-provisioned) or personal access token (inline PAT on the repo + manual webhook signing token).

See `website/content/deployment/gitlab-integration.md` for operator and team-admin steps.

**OAuth team connection (`auth_type=oauth`)**:

1. Team admin → **Team → Git Connections → Connect GitLab**.
2. Enter GitLab instance URL (cloud uses `https://gitlab.com`; self-hosted may use `http://` or `https://`).
3. Create a **Confidential** OAuth application on GitLab (User Settings → Applications).
4. Enter Application ID and Secret from that application in the connect dialog.
5. Redirect URI to register on GitLab: `{PUBLIC_API_URL}/api/v1/gitlab/oauth/callback` (shown in the UI via `GET /api/v1/gitlab/oauth/redirect-uri`; must match exactly).
6. Required scopes: `api`, `read_repository`, `read_user`
7. Runtime resolves OAuth access tokens from the connection (refresh token stored encrypted on the connection record).

Note: Cogito Review uses the confidential authorization-code flow. The GitLab application must be marked **Confidential**. Each team registers its own OAuth application on the target GitLab instance (unlike GitHub App, which is created once per deployment by the platform operator).

**OAuth repository integration**:

1. Team admin → **Settings → Repositories → GitLab → GitLab OAuth**.
2. Select the team OAuth connection and project from the repo picker.
3. Cogito Review auto-creates a project webhook at `/api/v1/webhooks/gitlab/{integration_id}` with merge request and note events.
4. Requires Maintainer or Owner on the GitLab project. GitLab.com requires `COGITO_REVIEW_PUBLIC_API_URL` to be an HTTPS URL GitLab can reach.

**Personal access token (`credential_method=pat`)** — repository setup only:

1. Team admin → **Settings → Repositories → GitLab → Personal access token**.
2. Enter repository path, PAT, and webhook signing token; Cogito Review creates or reuses a PAT on the repo for that instance.
3. Webhooks: `/api/v1/webhooks/gitlab/{integration_id}` — configure manually on the GitLab project with the signing token from the dialog.

- supports both token-style and signed webhook verification
- handles MR open, reopen, and update cases that represent code changes
- skips draft or work-in-progress merge requests

### Azure DevOps

Azure DevOps uses the same **two-layer** model as GitLab:

1. **Team Git connection** — Microsoft Entra ID OAuth only (`auth_type=oauth`). `instance_url` stores the Azure DevOps organization name (e.g. `contoso`).
2. **Repository integration** — OAuth (pick connection + repo; Service Hooks auto-provisioned) or personal access token (inline PAT on the repo + manual Service Hook Basic auth).

See `website/content/deployment/azure-devops-integration.md` for operator and team-admin steps.

**OAuth team connection (`auth_type=oauth`)**:

1. Team admin → **Team → Git Connections → Connect Azure DevOps**.
2. Enter organization name, Entra tenant ID, Application (client) ID, and client secret.
3. Redirect URI to register in Entra: `{PUBLIC_API_URL}/api/v1/ado/oauth/callback` (shown in the UI via `GET /api/v1/ado/oauth/redirect-uri`; must match exactly).
4. Required scope: `499b84ac-1321-427f-aa17-267ca6975798/.default offline_access` with Azure DevOps API delegated permissions.
5. Runtime resolves OAuth access tokens from the connection (refresh token stored encrypted on the connection record). API calls use Bearer tokens; PAT path continues to use Basic authentication.

Note: Cogito Review uses Microsoft Entra ID OAuth, not the deprecated Azure DevOps OAuth app flow. Each team registers its own Entra application (unlike GitHub App, which is created once per deployment by the platform operator). A future **platform Entra app** may simplify team setup.

**OAuth repository integration**:

1. Team admin → **Settings → Repositories → Azure DevOps → Azure DevOps OAuth**.
2. Select the team OAuth connection and repository from the repo picker.
3. Cogito Review auto-creates Service Hook subscriptions at `/api/v1/webhooks/azure-devops/{integration_id}` for pull request created, updated, and commented events.
4. Requires permission to create Service Hooks on the Azure DevOps project.

**Personal access token (`credential_method=pat`)** — repository setup only:

1. Team admin → **Settings → Repositories → Azure DevOps → Personal access token**.
2. Enter organization, `org/project/repo`, PAT, and Service Hook Basic auth username/password; Cogito Review creates or reuses a PAT on the repo for that organization.
3. Webhooks: `/api/v1/webhooks/azure-devops/{integration_id}` — configure Service Hooks manually on the Azure DevOps project.

- webhook authentication: Basic auth pair (`username:password` secret format)
- handles PR create and update events that represent code changes
- skips completed (non-active) pull requests in webhook parsing
- CI provider falls back to no-op in this codebase

### Bitbucket Cloud

Bitbucket Cloud uses the same **two-layer** model as GitLab and Azure DevOps:

1. **Team Git connection** — OAuth only (`auth_type=oauth`). `instance_url` stores the **workspace slug** (for example `magiskboy98`), not a full Bitbucket URL.
2. **Repository integration** — OAuth (pick connection + repository; webhooks auto-provisioned) or App Password (inline PAT on the repo + manual webhook secret).

See `website/content/deployment/bitbucket-integration.md` for operator and team-admin steps.

**OAuth team connection (`auth_type=oauth`)**:

1. Team admin → **Team → Git Connections → Connect Bitbucket**.
2. Enter **workspace slug**, OAuth Key, and OAuth Secret from a workspace OAuth consumer.
3. Redirect URI to register on Bitbucket: `{PUBLIC_API_URL}/api/v1/bitbucket/oauth/callback` (shown in the UI via `GET /api/v1/bitbucket/oauth/redirect-uri`; must match exactly).
4. Required consumer permissions map to scopes: `account`, `repository`, `pullrequest`, `pullrequest:write`, `webhook`. Add `pipeline` (read) for pipeline CI context in the agent.
5. Scopes are configured on the OAuth consumer in Bitbucket workspace settings, not in the authorize URL query string.
6. Runtime resolves OAuth access tokens from the connection (refresh token stored encrypted on the connection record).
7. After changing consumer permissions, the team must disconnect and reconnect so Bitbucket issues a new token.

**OAuth repository integration**:

1. Team admin → **Settings → Repositories → Bitbucket → Bitbucket OAuth**.
2. Select the team OAuth connection and repository from the repo picker.
3. Cogito Review auto-creates a repository webhook at `/api/v1/webhooks/bitbucket/{integration_id}` with events `pullrequest:created`, `pullrequest:updated`, `pullrequest:comment_created`.
4. Requires `COGITO_REVIEW_PUBLIC_API_URL` to be an HTTPS URL Bitbucket can reach (use a tunnel for local dev).

**App Password (`credential_method=pat`)** — repository setup only:

1. Team admin → **Settings → Repositories → Bitbucket → App Password**.
2. Enter `workspace/repo`, App Password, and webhook HMAC secret; Cogito Review creates or reuses a PAT on the repo for that workspace.
3. Webhooks: `/api/v1/webhooks/bitbucket/{integration_id}` — configure manually on the Bitbucket repository.

- webhook signature: HMAC (`X-Hub-Signature`)
- handled events: `pullrequest:created`, `pullrequest:updated` for review enqueue
- analytics feedback: threaded replies on AI inline comments via `pullrequest:comment_created`; exact keywords `Helpful` / `Not Helpful` (Bitbucket markdown backticks around the keyword are normalized)
- workspace preparation: agent fetches PR source branch (`head_ref`) or Bitbucket ref `refs/pull-requests/<id>/from` before creating the review worktree
- CI: commit statuses via `repository` scope; pipelines via `pipeline` scope — missing pipeline access degrades to no pipeline CI data without failing the review
- supports inline review comments and PR-level summary comments

### Bitbucket Data Center

- uses base URL plus bearer token for API access
- webhook authentication is modeled as a Basic auth pair
- supports PR open, reopened, and source-ref update events

## Analytics webhook events

Review analytics uses the same integration webhook URL as review enqueue, but
**additional events must be enabled manually** in each Git provider. Cogito Review
does not auto-subscribe analytics events.

| Provider | Events to enable | Notes |
| --- | --- | --- |
| GitHub | `pull_request`, `pull_request_review_comment` | GitHub App webhook (`/webhooks/github/app`) must subscribe to both events |
| GitLab | Merge request events, Comments (`Note Hook`) | Same project webhook URL |
| Bitbucket Cloud | `pullrequest:created`, `pullrequest:updated`, `pullrequest:comment_created` | OAuth auto-provisions all three; `comment_created` required for Helpful rate. `fulfilled` optional for merge metrics |
| Bitbucket Data Center | `pr:opened`, `pr:reopened`, `pr:merged`, `pr:comment:added` (or `pr:comment_added`) | Same webhook URL |
| Azure DevOps | Service hooks: `git.pullrequest.created`, `git.pullrequest.updated`, `git.pullrequest.commented.on` | Auto-provisioned for OAuth integrations; manual for PAT |

After enabling events, run **Recompute analytics** (or wait for the scheduled
rollup job) so metrics reflect newly ingested engagement events.

## How providers are used

### During webhook ingestion

The backend:

1. resolves the repository integration
2. builds the provider bundle
3. validates the webhook signature
4. parses the webhook

### During review execution

The agent:

1. fetches PR or MR metadata
2. prepares the local review workspace
3. publishes review output back to the provider

### During review display

The backend may rebuild the provider when returning review detail so it can generate:

- canonical PR URLs
- blob URLs for findings

## Adding a new Git provider

To add another provider, the current architecture expects work in these areas:

1. implement a provider class under `shared/coreview_shared/providers/git/`
2. support webhook verification and parsing
3. support metadata fetch and comment publishing
4. wire clone URL and workspace behavior
5. register the provider key in the factory
6. extend repository integration schema and storage if provider-specific credentials are needed
7. add tests for webhook parsing, signature validation, and review comment behavior

## Current architectural trade-off

The code favors a provider abstraction with a shared local git workflow rather than fully independent provider implementations.

Benefits:

- consistent diff generation
- less duplicated review preparation logic
- easier agent behavior across providers

Trade-off:

- providers still need careful API-specific handling for metadata and comment publishing
