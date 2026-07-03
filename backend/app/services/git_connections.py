import logging
from uuid import UUID

from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    GitConnectionCreate,
    GitConnectionListResponse,
    GitConnectionResponse,
    GitConnectionRevokeResponse,
    RemoteRepositoryItem,
    RemoteRepositoryListResponse,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import get_active_connection_for_team

logger = logging.getLogger(__name__)


def connection_status(connection: GitProviderConnectionRow) -> str:
    return "revoked" if connection.revoked_at else "connected"


def _instance_url_for_provider(git_provider: str, instance_url: str) -> str:
    if git_provider in {"github", "azure-devops", "bitbucket"}:
        return ""
    return instance_url.strip().rstrip("/")


async def to_git_connection_response(
    conn,
    row: GitProviderConnectionRow,
) -> GitConnectionResponse:
    linked_repo_count = await GitProviderConnectionRepository(conn).count_linked_repos(
        row.id
    )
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


async def create_git_connection(
    conn,
    team_id: UUID,
    payload: GitConnectionCreate,
    *,
    connected_by_user_id: UUID | None,
) -> GitConnectionResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)
    instance_url = _instance_url_for_provider(
        payload.git_provider,
        payload.instance_url,
    )
    if payload.auth_type == "pat" and not payload.token.strip():
        msg = "token is required for PAT connections"
        raise ValueError(msg)

    repo = GitProviderConnectionRepository(conn)
    row = await repo.create(
        team_id=team_id,
        git_provider=payload.git_provider,
        instance_url=instance_url,
        auth_type=payload.auth_type,
        secrets={"token": payload.token.strip()},
        external_account_id=payload.external_account_id.strip(),
        connected_by_user_id=connected_by_user_id,
    )
    provider = get_git_connection_provider(row.auth_type)
    result = await provider.validate_connection(row)
    if not result.ok:
        await conn.execute(
            "DELETE FROM git_provider_connections WHERE id = $1",
            row.id,
        )
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)

    logger.info(
        "Created git connection %s for team %s provider %s",
        row.id,
        team_id,
        payload.git_provider,
    )
    return await to_git_connection_response(conn, row)


async def revoke_git_connection(
    conn,
    team_id: UUID,
    connection_id: UUID,
) -> GitConnectionRevokeResponse:
    await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    repo = GitProviderConnectionRepository(conn)
    linked_repo_count = await repo.count_linked_repos(connection_id)
    row = await repo.revoke(connection_id)
    if row is None or row.revoked_at is None:
        msg = "git connection not found"
        raise ValueError(msg)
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
    provider = get_git_connection_provider(connection.auth_type)
    items, total = await provider.list_repositories(
        connection,
        search=search,
        limit=limit,
        offset=offset,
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
