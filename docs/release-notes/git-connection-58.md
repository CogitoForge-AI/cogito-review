# Release notes: Git Connection layer (#58)

## Breaking changes

- Per-repository Git API tokens (`github_token`, `gitlab_token`, `ado_pat`, `bitbucket_token`, `bitbucket_dc_token`) were removed from `repo_integrations`.
- Creating or updating a repository integration now requires a valid `connection_id` on the same team.
- The product UI no longer accepts PAT/token input on repository integration forms.

## Upgrade path

1. Run database migration `023_git_provider_connections.sql`.
2. Existing deployments: migration backfills one PAT connection per `(team, provider, instance)` from stored repo tokens and links integrations automatically.
3. Integrations that had no token are disabled (`enabled = false`) until an admin reconnects the provider under **Team → Git Connections**.
4. Verify each team has active connections for providers in use, then re-enable any disabled integrations if needed.

## New capabilities

- Team-scoped Git Connections with encrypted credential storage
- RBAC action `git_connection.manage` (default: `team_admin`)
- Repo picker API: `GET /api/v1/teams/{team_id}/git-connections/{id}/repositories`
- Frontend tab **Git Connections** on team detail

## Follow-up work

Provider-specific OAuth/App flows (#33, #59–#63) will register in the Git Connection provider registry without further schema changes.
