---
title: Configure RBAC
order: 5
---

# Configure RBAC

Cogito Review uses a hybrid role-based access control model with immutable role and action catalogs plus a mutable permission matrix for team-scoped actions.

## Core principles

- Authorization is action-based, not page-based.
- The backend is the source of truth.
- Missing permission or missing assignment means deny by default.
- Team ownership is the primary partition for repository and review access.

## Role model

### Organization roles

- `org_admin`
- `org_member`

Organization roles govern settings and organization-wide administration.

### Team roles

- `team_admin`
- `member`
- `viewer`

Team roles govern team membership management, repository access, and review operations inside a team.

<figure class="figure-shot">
<img src="/images/screenshots/rbac.png" alt="RBAC settings showing organization roles and team permission matrix" />
<figcaption>Settings → RBAC: review organization roles and tune the team-scoped permission matrix.</figcaption>
</figure>

## How permissions are evaluated

For organization-scoped actions, the backend checks the user's organization role against the permission catalog and matrix.

For team-scoped actions, the backend:

1. checks whether an `org_admin` override applies
2. otherwise resolves the user's role for the target team
3. evaluates the action against the team-scoped permission matrix

The frontend reads effective permissions from `GET /api/v1/auth/me` to hide or disable UI affordances, but denied API requests still return `403`.

## What org admins can change

The role, action, and scope catalogs are migration-managed and not editable at runtime.

Org admins can change:

- the allowed matrix for team-scoped actions
- organization role assignments
- team role assignments through team membership workflows

## Representative actions

Organization and settings actions include:

- `settings.sso.read`
- `settings.sso.update`
- `settings.llm.read`
- `settings.llm.update`
- `settings.rbac.read`
- `settings.rbac.update`
- `team.create`
- `team.delete`
- `user.read`

Team-scoped actions include:

- `team.read`
- `team.update`
- `team.member.add`
- `team.member.remove`
- `repo.read`
- `repo.create`
- `repo.update`
- `repo.delete`
- `review.read`
- `review.rerun`
- `review.finding.read`

## Product behavior worth knowing

- Review visibility is team-scoped because each review belongs to the team that owns the repository integration.
- `member` includes `review.rerun` by default, but an org admin can revoke it through the matrix.
- Local superusers do not bypass RBAC automatically. They are expected to hold `org_admin` through the normal role model.

## Operational guidance

- Treat team boundaries as the main data and permission boundary in the product.
- Review role defaults before onboarding a large set of repositories.
- Use the permission matrix to tune team autonomy without changing the underlying role catalog.

## Current limitations

- The deployment model is effectively single-organization per application instance.
- Some action keys exist in the catalog before they have fully separate dedicated routes.
- RBAC is enforced server-side, so custom frontend changes should never be treated as a permission boundary.
