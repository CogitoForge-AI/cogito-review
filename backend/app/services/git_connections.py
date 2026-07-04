import logging
from uuid import UUID

from coreview_shared.git.github_app import get_installation, list_app_installations

from app.config import get_code_review_settings, github_app_configured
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
    GitHubAppInstallUrlResponse,
    GitHubAppStatusResponse,
    RemoteRepositoryItem,
    RemoteRepositoryListResponse,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import get_active_connection_for_team
from app.services.github_app_pending import (
    get_pending_github_app_install,
    store_pending_github_app_install,
)
from app.services.github_app_state import create_github_app_install_state
from app.services.github_app_tokens import clear_installation_token_cache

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
    if (
        payload.git_provider == "github"
        and payload.auth_type == "pat"
        and not payload.repo_full_name.strip()
    ):
        msg = "repo_full_name is required for GitHub PAT connections"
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
    result = await provider.validate_connection(
        row,
        repo_full_name=payload.repo_full_name.strip(),
    )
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


def get_github_app_status() -> GitHubAppStatusResponse:
    settings = get_code_review_settings()
    configured = github_app_configured(settings)
    return GitHubAppStatusResponse(
        configured=configured,
        slug=settings.github_app_slug.strip() if configured else "",
    )


async def build_github_app_install_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
) -> GitHubAppInstallUrlResponse:
    if not github_app_configured():
        msg = "GitHub App is not configured on the server"
        raise ValueError(msg)
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)
    settings = get_code_review_settings()
    state = create_github_app_install_state(team_id=team_id, user_id=user_id)
    await store_pending_github_app_install(team_id=team_id, user_id=user_id)
    slug = settings.github_app_slug.strip()
    url = f"https://github.com/apps/{slug}/installations/new?state={state}"
    return GitHubAppInstallUrlResponse(url=url)


async def complete_github_app_install(
    conn,
    *,
    installation_id: int,
    team_id: UUID,
    connected_by_user_id: UUID,
) -> GitConnectionResponse:
    if not github_app_configured():
        msg = "GitHub App is not configured on the server"
        raise ValueError(msg)
    settings = get_code_review_settings()
    installation = await get_installation(
        settings.github_app_id.strip(),
        settings.github_app_private_key.strip(),
        installation_id,
    )
    repo = GitProviderConnectionRepository(conn)
    await repo.revoke_active_for_team_provider(
        team_id=team_id,
        git_provider="github",
        instance_url="",
        auth_type="app",
    )
    row = await repo.create(
        team_id=team_id,
        git_provider="github",
        instance_url="",
        auth_type="app",
        secrets={},
        external_account_id=installation.account_login,
        installation_id=installation.installation_id,
        connected_by_user_id=connected_by_user_id,
    )
    provider = get_git_connection_provider("app")
    result = await provider.validate_connection(row)
    if not result.ok:
        await conn.execute(
            "DELETE FROM git_provider_connections WHERE id = $1",
            row.id,
        )
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)
    clear_installation_token_cache(installation.installation_id)
    logger.info(
        "Created GitHub App connection %s for team %s installation %s",
        row.id,
        team_id,
        installation_id,
    )
    return await to_git_connection_response(conn, row)


async def _active_github_app_connection(
    conn,
    team_id: UUID,
) -> GitProviderConnectionRow | None:
    rows = await GitProviderConnectionRepository(conn).list_for_team(team_id)
    for row in rows:
        if row.git_provider == "github" and row.auth_type == "app":
            return row
    return None


async def _resolve_unlinked_installation_id(conn) -> int | None:
    settings = get_code_review_settings()
    app_id = settings.github_app_id.strip()
    private_key = settings.github_app_private_key.strip()
    installations = await list_app_installations(app_id, private_key)
    if not installations:
        return None
    repo = GitProviderConnectionRepository(conn)
    linked_ids = await repo.list_active_github_installation_ids()
    unlinked = [
        installation.installation_id
        for installation in installations
        if installation.installation_id not in linked_ids
    ]
    if not unlinked:
        return None
    return unlinked[-1]


async def finish_github_app_install(
    conn,
    *,
    team_id: UUID,
    connected_by_user_id: UUID,
) -> GitConnectionResponse:
    if not github_app_configured():
        msg = "GitHub App is not configured on the server"
        raise ValueError(msg)

    existing = await _active_github_app_connection(conn, team_id)
    if existing is not None:
        return await to_git_connection_response(conn, existing)

    pending = await get_pending_github_app_install(team_id)
    installation_id = await _resolve_unlinked_installation_id(conn)
    if installation_id is None:
        msg = (
            "No GitHub App installation found. Complete installation on GitHub, "
            "then return to this page."
        )
        raise ValueError(msg)

    return await complete_github_app_install(
        conn,
        installation_id=installation_id,
        team_id=team_id,
        connected_by_user_id=pending.user_id if pending else connected_by_user_id,
    )


async def complete_github_app_install_from_webhook(
    conn,
    *,
    installation_id: int,
) -> GitConnectionResponse | None:
    from app.services.github_app_pending import consume_pending_github_app_install

    pending = await consume_pending_github_app_install()
    if pending is None:
        logger.info(
            "Ignoring GitHub App installation %s webhook without pending install",
            installation_id,
        )
        return None

    existing = await GitProviderConnectionRepository(
        conn
    ).get_active_by_installation_id(installation_id)
    if existing is not None:
        return await to_git_connection_response(conn, existing)

    return await complete_github_app_install(
        conn,
        installation_id=installation_id,
        team_id=pending.team_id,
        connected_by_user_id=pending.user_id,
    )


async def revoke_connection_by_installation_id(
    conn,
    installation_id: int,
) -> None:
    repo = GitProviderConnectionRepository(conn)
    connection = await repo.get_active_by_installation_id(installation_id)
    if connection is None:
        return
    await repo.revoke(connection.id)
    clear_installation_token_cache(installation_id)
    await conn.execute(
        """
        UPDATE repo_integrations
        SET enabled = false, updated_at = now()
        WHERE connection_id = $1
        """,
        connection.id,
    )
    logger.info(
        "Revoked GitHub App connection %s for deleted installation %s",
        connection.id,
        installation_id,
    )
