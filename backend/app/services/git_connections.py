import logging
from typing import Literal
from uuid import UUID

from coreview_shared.git.ado_oauth import normalize_ado_organization
from coreview_shared.git.bitbucket_dc import (
    normalize_base_url as normalize_bitbucket_dc_base_url,
)
from coreview_shared.git.bitbucket_oauth import normalize_bitbucket_workspace
from coreview_shared.git.gitlab_oauth import normalize_gitlab_instance_url

from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    AdoOAuthAuthorizeUrlResponse,
    BitbucketOAuthAuthorizeUrlResponse,
    GitConnectionListResponse,
    GitConnectionResponse,
    GitConnectionRevokeResponse,
    GitHubAppInstallUrlResponse,
    GitHubAppStatusResponse,
    GitHubOAuthAuthorizeUrlResponse,
    GitLabOAuthAuthorizeUrlResponse,
    RemoteRepositoryItem,
    RemoteRepositoryListResponse,
)
from app.services.git_connection_flows.finalize import (
    GitConnectionRevokeBlockedError,
    disable_linked_integrations,
    finalize_connection_revoke,
)
from app.services.git_connection_flows.registry import (
    get_git_app_flow,
    get_oauth_flow,
    revoke_connection_for_row,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import get_active_connection_for_team
from app.services.system_settings import load_github_app_credentials

logger = logging.getLogger(__name__)


def connection_status(connection: GitProviderConnectionRow) -> str:
    return "revoked" if connection.revoked_at else "connected"


def _instance_url_for_provider(git_provider: str, instance_url: str) -> str:
    if git_provider == "github":
        return ""
    if git_provider == "bitbucket":
        trimmed = instance_url.strip()
        if not trimmed:
            return ""
        return normalize_bitbucket_workspace(trimmed)
    if git_provider == "azure-devops":
        return normalize_ado_organization(instance_url)
    if git_provider == "gitlab":
        return normalize_gitlab_instance_url(instance_url)
    if git_provider == "bitbucket-dc":
        return normalize_bitbucket_dc_base_url(instance_url)
    return instance_url.strip().rstrip("/")


async def to_git_connection_response(
    conn,
    row: GitProviderConnectionRow,
) -> GitConnectionResponse:
    repo = GitProviderConnectionRepository(conn)
    linked_repo_count = await repo.count_linked_repos(row.id)
    active_linked_repo_count = await repo.count_active_linked_repos(row.id)
    return GitConnectionResponse(
        id=row.id,
        team_id=row.team_id,
        git_provider=row.git_provider,
        instance_url=row.instance_url,
        auth_type=row.auth_type,
        external_account_id=row.external_account_id,
        installation_id=row.installation_id,
        status=connection_status(row),
        connected_by_user_id=row.connected_by_user_id,
        connected_at=row.connected_at,
        revoked_at=row.revoked_at,
        linked_repo_count=linked_repo_count,
        active_linked_repo_count=active_linked_repo_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def list_git_connections_for_team(
    conn,
    team_id: UUID,
) -> GitConnectionListResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)
    rows = await GitProviderConnectionRepository(conn).list_for_team(team_id)
    items = [await to_git_connection_response(conn, row) for row in rows]
    return GitConnectionListResponse(items=items, total=len(items))


async def get_git_connection(
    conn,
    team_id: UUID,
    connection_id: UUID,
) -> GitConnectionResponse:
    row = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    return await to_git_connection_response(conn, row)


async def revoke_git_connection(
    conn,
    team_id: UUID,
    connection_id: UUID,
    *,
    source: Literal["user", "provider"] = "user",
) -> GitConnectionRevokeResponse:
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    repo = GitProviderConnectionRepository(conn)
    linked_repo_count = await repo.count_linked_repos(connection_id)
    if source == "user":
        active_count = await repo.count_active_linked_repos(connection_id)
        if active_count > 0:
            msg = (
                "Disable or remove all linked repositories before revoking "
                "this connection"
            )
            raise GitConnectionRevokeBlockedError(msg)
    await revoke_connection_for_row(connection)
    if source == "provider":
        await disable_linked_integrations(conn, connection_id)
    row = await finalize_connection_revoke(conn, connection_id)
    logger.info("Revoked git connection %s for team %s", connection_id, team_id)
    return GitConnectionRevokeResponse(
        id=row.id,
        revoked_at=row.revoked_at,
        linked_repo_count=linked_repo_count,
    )


async def list_connection_repositories(
    conn,
    team_id: UUID,
    connection_id: UUID,
    *,
    search: str = "",
    limit: int,
    offset: int,
) -> RemoteRepositoryListResponse:
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    provider = get_git_connection_provider(connection)
    items, total = await provider.list_repositories(
        connection,
        search=search,
        limit=limit,
        offset=offset,
        conn=conn,
    )
    return RemoteRepositoryListResponse(
        items=[
            RemoteRepositoryItem(
                id=item.id,
                full_name=item.full_name,
                name=item.name,
                url=item.url,
            )
            for item in items
        ],
        total=total,
    )


async def get_github_app_status(conn) -> GitHubAppStatusResponse:
    flow = get_git_app_flow("github")
    configured = await flow.is_configured(conn)
    credentials = await load_github_app_credentials(conn)
    return GitHubAppStatusResponse(
        configured=configured,
        slug=credentials.github_app_slug.strip() if configured else "",
    )


async def build_github_app_install_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
) -> GitHubAppInstallUrlResponse:
    return await get_git_app_flow("github").build_install_url(
        conn,
        team_id,
        user_id=user_id,
    )


async def complete_github_app_install(
    conn,
    *,
    installation_id: int,
    team_id: UUID,
    connected_by_user_id: UUID,
) -> GitConnectionResponse:
    return await get_git_app_flow("github").complete_install(
        conn,
        installation_id=installation_id,
        team_id=team_id,
        connected_by_user_id=connected_by_user_id,
    )


async def finish_github_app_install(
    conn,
    *,
    team_id: UUID,
    connected_by_user_id: UUID,
) -> GitConnectionResponse:
    return await get_git_app_flow("github").finish_install(
        conn,
        team_id=team_id,
        connected_by_user_id=connected_by_user_id,
    )


async def complete_github_app_install_from_webhook(
    conn,
    *,
    installation_id: int,
) -> GitConnectionResponse | None:
    return await get_git_app_flow("github").complete_install_from_webhook(
        conn,
        installation_id=installation_id,
    )


async def revoke_connection_by_installation_id(
    conn,
    installation_id: int,
) -> None:
    await get_git_app_flow("github").revoke_by_installation_id(conn, installation_id)


async def build_gitlab_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    instance_url: str,
    client_id: str,
    client_secret: str,
) -> GitLabOAuthAuthorizeUrlResponse:
    return await get_oauth_flow("gitlab").build_authorize_url(
        conn,
        team_id,
        user_id=user_id,
        instance_url=instance_url,
        client_id=client_id,
        client_secret=client_secret,
    )


async def complete_gitlab_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    return await get_oauth_flow("gitlab").complete_callback(
        conn,
        code=code,
        state=state,
    )


async def build_ado_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    organization: str,
    tenant_id: str,
    client_id: str,
    client_secret: str,
) -> AdoOAuthAuthorizeUrlResponse:
    return await get_oauth_flow("azure-devops").build_authorize_url(
        conn,
        team_id,
        user_id=user_id,
        organization=organization,
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
    )


async def complete_ado_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    return await get_oauth_flow("azure-devops").complete_callback(
        conn,
        code=code,
        state=state,
    )


async def build_bitbucket_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    workspace: str,
    client_id: str,
    client_secret: str,
) -> BitbucketOAuthAuthorizeUrlResponse:
    return await get_oauth_flow("bitbucket").build_authorize_url(
        conn,
        team_id,
        user_id=user_id,
        workspace=workspace,
        client_id=client_id,
        client_secret=client_secret,
    )


async def complete_bitbucket_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    return await get_oauth_flow("bitbucket").complete_callback(
        conn,
        code=code,
        state=state,
    )


async def build_github_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    client_id: str,
    client_secret: str,
) -> GitHubOAuthAuthorizeUrlResponse:
    return await get_oauth_flow("github").build_authorize_url(
        conn,
        team_id,
        user_id=user_id,
        client_id=client_id,
        client_secret=client_secret,
    )


async def complete_github_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    return await get_oauth_flow("github").complete_callback(
        conn,
        code=code,
        state=state,
    )
