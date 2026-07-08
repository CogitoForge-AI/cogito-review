from fastapi import APIRouter

from app.api.v1 import (
    ado_oauth,
    agent_callbacks,
    auth,
    bitbucket_oauth,
    dashboard,
    git_connections,
    git_providers,
    github_app,
    github_oauth,
    gitlab_oauth,
    health,
    identity_provider,
    install,
    llm_providers,
    org_repositories,
    rbac_settings,
    repos,
    reviews,
    system_settings,
    team_repos,
    teams,
    usage,
    users,
    webhooks,
)

api_router = APIRouter(prefix="/api")
v1_router = APIRouter(prefix="/v1")
v1_router.include_router(health.router, tags=["health"])
v1_router.include_router(install.router, prefix="/install", tags=["install"])
v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])
v1_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
v1_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
v1_router.include_router(
    org_repositories.router,
    prefix="/repositories",
    tags=["repositories"],
)
v1_router.include_router(users.router, prefix="/users", tags=["users"])
v1_router.include_router(teams.router, prefix="/teams", tags=["teams"])
v1_router.include_router(
    team_repos.router,
    prefix="/teams/{team_id}/repos",
    tags=["repos"],
)
v1_router.include_router(
    git_connections.router,
    prefix="/teams/{team_id}/git-connections",
    tags=["git-connections"],
)
v1_router.include_router(
    git_providers.router,
    prefix="/git-providers",
    tags=["git-providers"],
)
v1_router.include_router(
    github_app.router,
    prefix="/github/app",
    tags=["github-app"],
)
v1_router.include_router(
    github_oauth.router,
    prefix="/github/oauth",
    tags=["github-oauth"],
)
v1_router.include_router(
    gitlab_oauth.router,
    prefix="/gitlab/oauth",
    tags=["gitlab-oauth"],
)
v1_router.include_router(
    ado_oauth.router,
    prefix="/ado/oauth",
    tags=["ado-oauth"],
)
v1_router.include_router(
    bitbucket_oauth.router,
    prefix="/bitbucket/oauth",
    tags=["bitbucket-oauth"],
)
v1_router.include_router(
    identity_provider.router,
    prefix="/settings/identity-provider",
    tags=["identity-provider"],
)
v1_router.include_router(
    llm_providers.router,
    prefix="/settings/llm-providers",
    tags=["llm-providers"],
)
v1_router.include_router(
    rbac_settings.router,
    prefix="/settings/rbac",
    tags=["rbac"],
)
v1_router.include_router(usage.router, prefix="/usage", tags=["usage"])
v1_router.include_router(
    system_settings.router,
    prefix="/settings/system",
    tags=["system-settings"],
)
v1_router.include_router(
    repos.router,
    prefix="/settings/repos",
    tags=["repos-legacy"],
)
v1_router.include_router(webhooks.router, prefix="/webhooks", tags=["webhooks"])
v1_router.include_router(agent_callbacks.router, prefix="/agent", tags=["agent"])
api_router.include_router(v1_router)
