---
title: Security overview
order: 1
---

# Security overview

Cogito Review has four major security boundaries:

- browser user authentication and authorization
- Git provider webhook authenticity
- agent callback authenticity
- storage and handling of operational secrets

## Authentication

Current browser login modes are:

- local administrator login
- OIDC SSO
- SAML 2.0 SSO

Session behavior is backed by Redis and delivered through an HTTP-only session cookie.

## Authorization

Authorization is enforced in the backend through RBAC.

Important properties:

- UI visibility does not grant access
- API handlers still enforce permission checks server-side
- repository and review access are team-scoped
- settings changes require explicit organization-scoped permissions

## Webhook verification

Inbound Git webhooks are validated against the configured repository integration secrets before review processing continues.

Current verification styles include:

- GitHub HMAC SHA-256
- GitLab token or signed verification
- Azure DevOps shared credential pair
- Bitbucket Cloud HMAC
- Bitbucket Data Center shared credential pair

## Agent callback verification

The agent does not write directly to the database. It reports results to the backend through a signed callback endpoint.

Protection includes:

- HMAC SHA-256 signature in `X-Review-Signature-256`
- payload schema validation
- review existence checks before state mutation

## Secret handling

Sensitive values include:

- LLM API tokens
- Git provider tokens
- webhook secrets
- OIDC client secrets
- SAML private keys

Current storage model:

- persisted in PostgreSQL where needed
- selected secrets encrypted with Fernet
- sensitive UI responses expose configured booleans instead of raw secret values

Production deployments should provide a dedicated `COGITO_REVIEW_SECRETS_ENCRYPTION_KEY`.

## Agent isolation

The review agent is intentionally separated from the main application database.

Security benefits:

- per-review runtime input only
- no direct backend data mutation
- one-shot lifecycle
- authenticated callback-only state return

## Operational risk to understand

The worker needs Docker socket access for the implemented runtime path. That is privileged host access and should be treated as such.

Practical implications:

- restrict worker access tightly
- do not expose the Docker socket beyond what review execution needs
- keep the agent image minimal and controlled

## Current posture summary

Implemented today:

- backend-side RBAC checks
- signed webhook validation
- signed agent callbacks
- encrypted storage for selected secrets
- isolated callback-only agent execution

Still important operational caveats:

- Docker socket access is powerful
- PostgreSQL protection matters because it stores operational credentials
- the Kubernetes isolation story should be treated as an evolving path, not a substitute claim for the current Docker model
