# Release notes: GitHub App support (#33)

## Breaking changes

- GitHub.com team connections must use **GitHub App** (`auth_type=app`). Creating a GitHub PAT connection via API returns `400`.
- Migration `024_github_app_only.sql` revokes existing GitHub PAT connections and disables linked repository integrations until teams reconnect via the App.

## Upgrade path

1. Configure `COGITO_REVIEW_GITHUB_APP_ID`, `COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY`, `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET`, and `COGITO_REVIEW_GITHUB_APP_SLUG` on the server.
2. Run migration `024_github_app_only.sql`.
3. Team admins reconnect GitHub under **Team → Git Connections → Install GitHub App**.
4. Re-enable repository integrations and verify PR webhooks via the App endpoint.

## New capabilities

- GitHub App install URL and OAuth-style callback flow
- Installation access token minting at review runtime
- App-level webhook endpoint `/api/v1/webhooks/github/app`
- Repo picker lists installation repositories via GitHub App API
