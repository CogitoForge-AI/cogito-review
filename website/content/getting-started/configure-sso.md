---
title: Configure SSO
order: 4
---

# Configure SSO

Cogito Review supports browser login through organization-managed identity providers in addition to the local bootstrap administrator flow.

## Supported protocols

- OIDC
- SAML 2.0

Configuration is organization-scoped and stored in PostgreSQL.

## Provider presets

The current codebase includes preset-driven configuration support for common providers:

<div class="logo-grid">
<div class="logo-card"><img src="/images/logos/sso/google.svg" alt="" /><span>Google Workspace</span></div>
<div class="logo-card"><img src="/images/logos/sso/entra.svg" alt="" /><span>Microsoft Entra ID</span></div>
<div class="logo-card"><img src="/images/logos/sso/okta.svg" alt="" /><span>Okta</span></div>
<div class="logo-card"><img src="/images/logos/sso/keycloak.svg" alt="" /><span>Keycloak</span></div>
<div class="logo-card"><img src="/images/logos/sso/auth0.svg" alt="" /><span>Auth0</span></div>
<div class="logo-card"><img src="/images/logos/sso/custom-oidc.svg" alt="" /><span>Custom OIDC</span></div>
<div class="logo-card"><img src="/images/logos/sso/saml.svg" alt="" /><span>SAML 2.0</span></div>
</div>

<figure class="figure-shot">
<img src="/images/screenshots/sso-providers.png" alt="Identity provider settings with SSO provider picker" />
<figcaption>Settings → Identity Provider: choose a preset, configure OIDC or SAML values, and enable browser SSO.</figcaption>
</figure>

## Current scope

The current implementation supports one configured identity provider per organization. End users do not get a multi-provider chooser.

## Admin API and UI surface

Relevant settings are exposed through:

- **Settings -> Identity Provider** in the web UI
- `GET /api/v1/settings/identity-provider`
- `PUT /api/v1/settings/identity-provider`
- `DELETE /api/v1/settings/identity-provider`

The login screen uses `GET /api/v1/auth/idp` to determine whether SSO is enabled and how the provider should be presented.

## OIDC flow

The OIDC flow is:

1. an admin configures issuer and client credentials
2. the backend creates the authorization request
3. the user authenticates with the provider
4. the backend exchanges the code for tokens
5. the backend reads user information and maps claims
6. a local session is created

The backend supports standard OIDC discovery and optional manual override for authorization, token, and userinfo endpoints.

## SAML flow

The SAML flow is:

1. an admin configures the IdP or imports metadata
2. the backend ensures service-provider credentials exist
3. the user is redirected to the IdP login
4. the assertion is posted to the ACS endpoint
5. the backend validates the response and maps attributes
6. a local session is created

The system can generate SP certificates automatically or accept manually supplied SP credentials through the settings API.

Presets help with defaults and expected field groups, but the actual runtime behavior still depends on the configured protocol values.

## Claim mapping and provisioning

SSO configuration supports claim mapping for:

- email
- name
- subject

On successful login, the backend provisions or updates the user locally. This is just-in-time user provisioning, not SCIM or external directory synchronization.

## Security considerations

- OIDC client secrets are stored encrypted.
- SAML private keys are stored encrypted.
- SAML metadata fetch requires HTTPS and rejects private, loopback, and reserved addresses.
- Redirect targets are normalized against the configured frontend origin.

## Current limitations

- one identity provider per organization
- no end-user provider chooser
- no SCIM provisioning
- no built-in group-to-role synchronization
- local admin login still remains the fallback path for bootstrap and emergency access
