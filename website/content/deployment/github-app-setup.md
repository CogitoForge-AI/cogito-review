---
title: GitHub App setup
order: 3
---

# GitHub App setup

GitHub.com integrations use a **GitHub App** team connection. Team admins install the app from the product UI; platform operators configure server-side credentials once per deployment.

## Roles

| Role | Responsibility |
| --- | --- |
| Platform operator | Create or manage the GitHub App, configure `COGITO_REVIEW_GITHUB_APP_*` env vars |
| Team admin | **Team → Git Connections → Connect GitHub → Install GitHub App** |

Team admins do **not** need the private key or other server secrets.

## Create a GitHub App

1. Open [GitHub Developer settings → GitHub Apps](https://github.com/settings/apps) and choose **New GitHub App** (or use the shared public **Cogito Review** app if your deployment provides one).
2. Set **Setup URL** to `{your-backend}/api/v1/github/app/callback`.
3. Set **Webhook URL** to `{your-backend}/api/v1/webhooks/github/app`.
4. **Repository permissions:**
   - Contents: Read
   - Pull requests: Read & write
   - Checks: Read
   - Metadata: Read
5. **Subscribe to events:** `pull_request`, `installation`, `installation_repositories`.
6. Click **Generate a private key** and save the downloaded `.pem` file securely (GitHub shows it only once).
7. Note the **App ID**, **App slug**, and **Webhook secret** on the App settings page.

## Environment variables

| Variable | Description |
| --- | --- |
| `COGITO_REVIEW_GITHUB_APP_ID` | App ID from GitHub |
| `COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY` | PEM private key (see below) |
| `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET` | Webhook secret from GitHub |
| `COGITO_REVIEW_GITHUB_APP_SLUG` | App slug used in the install URL (for example `cogito-review`) |

Also set `COGITO_REVIEW_FRONTEND_URL` so the install callback can redirect back to **Team → Git Connections**.

## `COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY`

This key lets the backend act as the GitHub App when talking to GitHub’s API.

**Used to:**

- Sign App JWTs (~9 minute lifetime) with `iss` = App ID
- Mint **installation access tokens** for reviews and repo listing
- Fetch installation metadata after a team admin completes the install flow

**Not used for:**

- Storing long-lived user PATs (GitHub.com does not use PAT connections)
- Verifying inbound webhooks (that is `COGITO_REVIEW_GITHUB_APP_WEBHOOK_SECRET`)

**Configure the key** using one of these formats:

```bash
# Option A: PEM in .env (escape newlines between PEM lines)
COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY="<paste-pem-with-escaped-newlines>"

# Option B: base64-encoded PEM
COGITO_REVIEW_GITHUB_APP_PRIVATE_KEY="$(base64 < github-app.pem | tr -d '\n')"
```

**Docker Compose:** load from an `env_file` or a secrets file that is not committed.

**Kubernetes:** store in a `Secret` and mount or inject as an environment variable; see [Kubernetes deployment](kubernetes.md).

**Security:** never commit `.pem` files. To rotate, generate a new key in GitHub, update the env var, and restart API/worker pods.

## Team admin flow

After operator configuration:

1. Open **Team → Git Connections → Connect GitHub**.
2. Click **Install GitHub App** and select org/account repositories on GitHub.
3. Add repository integrations from the repo picker; webhook setup is handled by the App.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Connect button disabled | All four `COGITO_REVIEW_GITHUB_APP_*` vars set; API restarted |
| Install callback fails | Setup URL matches backend; `COGITO_REVIEW_FRONTEND_URL` correct |
| Reviews fail with 401/403 | App ID matches private key; installation still active on GitHub |
| Webhooks ignored | Webhook URL and secret match GitHub App settings |
