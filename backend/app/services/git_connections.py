import logging
from uuid import UUID

from coreview_shared.git.ado_oauth import (
    build_authorize_url as build_ado_authorize_url,
)
from coreview_shared.git.ado_oauth import (
    exchange_authorization_code as exchange_ado_authorization_code,
)
from coreview_shared.git.ado_oauth import (
    get_current_user as get_ado_current_user,
)
from coreview_shared.git.ado_oauth import (
    normalize_ado_organization,
    normalize_entra_tenant_id,
    validate_ado_organization,
)
from coreview_shared.git.bitbucket_dc import (
    normalize_base_url as normalize_bitbucket_dc_base_url,
)
from coreview_shared.git.bitbucket_oauth import (
    build_authorize_url as build_bitbucket_authorize_url,
)
from coreview_shared.git.bitbucket_oauth import (
    exchange_authorization_code as exchange_bitbucket_authorization_code,
)
from coreview_shared.git.bitbucket_oauth import (
    get_current_user as get_bitbucket_current_user,
)
from coreview_shared.git.bitbucket_oauth import (
    normalize_bitbucket_workspace,
    validate_bitbucket_workspace_access,
)
from coreview_shared.git.github_app import get_installation, list_app_installations
from coreview_shared.git.gitlab_oauth import (
    build_authorize_url,
    exchange_authorization_code,
    get_current_user,
    normalize_gitlab_instance_url,
    validate_gitlab_instance,
)

from app.config import get_code_review_settings, github_app_configured
from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    AdoOAuthAuthorizeUrlResponse,
    BitbucketOAuthAuthorizeUrlResponse,
    GitConnectionCreate,
    GitConnectionListResponse,
    GitConnectionResponse,
    GitConnectionRevokeResponse,
    GitHubAppInstallUrlResponse,
    GitHubAppStatusResponse,
    GitLabOAuthAuthorizeUrlResponse,
    RemoteRepositoryItem,
    RemoteRepositoryListResponse,
)
from app.services.ado_oauth_pending import (
    consume_pending_ado_oauth,
    store_pending_ado_oauth,
)
from app.services.ado_oauth_pending import (
    new_pending_key as new_ado_pending_key,
)
from app.services.ado_oauth_state import (
    create_ado_oauth_state,
    verify_ado_oauth_state,
)
from app.services.ado_oauth_tokens import (
    clear_ado_oauth_token_cache,
    prime_ado_oauth_token_cache,
)
from app.services.bitbucket_oauth_pending import (
    consume_pending_bitbucket_oauth,
    store_pending_bitbucket_oauth,
)
from app.services.bitbucket_oauth_pending import (
    new_pending_key as new_bitbucket_pending_key,
)
from app.services.bitbucket_oauth_state import (
    create_bitbucket_oauth_state,
    verify_bitbucket_oauth_state,
)
from app.services.bitbucket_oauth_tokens import (
    clear_bitbucket_oauth_token_cache,
    prime_bitbucket_oauth_token_cache,
)
from app.services.git_connection_providers.ado_oauth import ado_oauth_redirect_uri
from app.services.git_connection_providers.bitbucket_oauth import (
    bitbucket_oauth_redirect_uri,
)
from app.services.git_connection_providers.gitlab_oauth import gitlab_oauth_redirect_uri
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import get_active_connection_for_team
from app.services.github_app_pending import (
    get_pending_github_app_install,
    store_pending_github_app_install,
)
from app.services.github_app_state import create_github_app_install_state
from app.services.github_app_tokens import clear_installation_token_cache
from app.services.gitlab_oauth_pending import (
    consume_pending_gitlab_oauth,
    new_pending_key,
    store_pending_gitlab_oauth,
)
from app.services.gitlab_oauth_state import (
    create_gitlab_oauth_state,
    verify_gitlab_oauth_state,
)
from app.services.gitlab_oauth_tokens import (
    clear_gitlab_oauth_token_cache,
    prime_gitlab_oauth_token_cache,
)

logger = logging.getLogger(__name__)


def connection_status(connection: GitProviderConnectionRow) -> str:
    return "revoked" if connection.revoked_at else "connected"


def _instance_url_for_provider(git_provider: str, instance_url: str) -> str:
    if git_provider == "github":
        return ""
    if git_provider == "bitbucket":
        # OAuth connections store workspace slug in instance_url; PAT uses "".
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
    if payload.git_provider == "bitbucket-dc":
        if not instance_url:
            msg = "instance_url is required for Bitbucket DC connections"
            raise ValueError(msg)
        if payload.auth_type != "pat":
            msg = "Bitbucket DC only supports PAT connections"
            raise ValueError(msg)

    repo = GitProviderConnectionRepository(conn)
    token = payload.token.strip()
    existing = None
    if payload.git_provider == "bitbucket-dc" and payload.auth_type == "pat":
        existing = await repo.get_active_for_team_provider(
            team_id=team_id,
            git_provider="bitbucket-dc",
            instance_url=instance_url,
            auth_type="pat",
        )
    if existing is not None:
        updated = await repo.update_secrets(existing.id, {"token": token})
        if updated is None:
            msg = "git connection not found"
            raise ValueError(msg)
        row = updated
    else:
        row = await repo.create(
            team_id=team_id,
            git_provider=payload.git_provider,
            instance_url=instance_url,
            auth_type=payload.auth_type,
            secrets={"token": token},
            external_account_id=payload.external_account_id.strip(),
            connected_by_user_id=connected_by_user_id,
        )
    provider = get_git_connection_provider(row)
    result = await provider.validate_connection(
        row,
        repo_full_name=payload.repo_full_name.strip(),
    )
    if not result.ok:
        if existing is None:
            await conn.execute(
                "DELETE FROM git_provider_connections WHERE id = $1",
                row.id,
            )
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)

    action = "Updated" if existing is not None else "Created"
    logger.info(
        "%s git connection %s for team %s provider %s",
        action,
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
    if row.git_provider == "gitlab" and row.auth_type == "oauth":
        clear_gitlab_oauth_token_cache(row.id)
    if row.git_provider == "azure-devops" and row.auth_type == "oauth":
        clear_ado_oauth_token_cache(row.id)
    if row.git_provider == "bitbucket" and row.auth_type == "oauth":
        clear_bitbucket_oauth_token_cache(row.id)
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
    provider = get_git_connection_provider(row)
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


async def build_gitlab_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    instance_url: str,
    client_id: str,
    client_secret: str,
) -> GitLabOAuthAuthorizeUrlResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)

    normalized_instance = _instance_url_for_provider("gitlab", instance_url)
    trimmed_client_id = client_id.strip()
    trimmed_client_secret = client_secret.strip()
    if not trimmed_client_id or not trimmed_client_secret:
        msg = "client_id and client_secret are required"
        raise ValueError(msg)

    await validate_gitlab_instance(normalized_instance)
    pending_key = new_pending_key()
    await store_pending_gitlab_oauth(
        pending_key=pending_key,
        instance_url=normalized_instance,
        client_id=trimmed_client_id,
        client_secret=trimmed_client_secret,
    )
    state = create_gitlab_oauth_state(
        team_id=team_id,
        user_id=user_id,
        pending_key=pending_key,
    )
    redirect_uri = gitlab_oauth_redirect_uri()
    url = build_authorize_url(
        instance_url=normalized_instance,
        client_id=trimmed_client_id,
        redirect_uri=redirect_uri,
        state=state,
    )
    return GitLabOAuthAuthorizeUrlResponse(url=url)


async def complete_gitlab_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    team_id, user_id, pending_key = verify_gitlab_oauth_state(state)
    pending = await consume_pending_gitlab_oauth(pending_key)
    if pending is None:
        msg = "GitLab OAuth session expired or not found"
        raise ValueError(msg)

    redirect_uri = gitlab_oauth_redirect_uri()
    tokens = await exchange_authorization_code(
        instance_url=pending["instance_url"],
        client_id=pending["client_id"],
        client_secret=pending["client_secret"],
        code=code,
        redirect_uri=redirect_uri,
    )
    user = await get_current_user(
        tokens.access_token,
        instance_url=pending["instance_url"],
    )

    repo = GitProviderConnectionRepository(conn)
    await repo.revoke_active_for_team_provider(
        team_id=team_id,
        git_provider="gitlab",
        instance_url=pending["instance_url"],
        auth_type="oauth",
    )
    row = await repo.create(
        team_id=team_id,
        git_provider="gitlab",
        instance_url=pending["instance_url"],
        auth_type="oauth",
        secrets={
            "client_id": pending["client_id"],
            "client_secret": pending["client_secret"],
            "access_token": tokens.access_token,
            "refresh_token": tokens.refresh_token,
            "expires_at": str(tokens.expires_at),
        },
        external_account_id=user.username,
        connected_by_user_id=user_id,
    )
    prime_gitlab_oauth_token_cache(
        row.id,
        access_token=tokens.access_token,
        expires_at=tokens.expires_at,
    )
    provider = get_git_connection_provider(row)
    result = await provider.validate_connection(row)
    if not result.ok:
        await conn.execute(
            "DELETE FROM git_provider_connections WHERE id = $1",
            row.id,
        )
        clear_gitlab_oauth_token_cache(row.id)
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)

    logger.info(
        "Created GitLab OAuth connection %s for team %s instance %s",
        row.id,
        team_id,
        pending["instance_url"] or "gitlab.com",
    )
    return await to_git_connection_response(conn, row)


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
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)

    normalized_org = _instance_url_for_provider("azure-devops", organization)
    if not normalized_org:
        msg = "Azure DevOps organization name is required"
        raise ValueError(msg)
    trimmed_client_id = client_id.strip()
    trimmed_client_secret = client_secret.strip()
    trimmed_tenant_id = normalize_entra_tenant_id(tenant_id)
    if not trimmed_client_id or not trimmed_client_secret:
        msg = "client_id and client_secret are required"
        raise ValueError(msg)

    pending_key = new_ado_pending_key()
    await store_pending_ado_oauth(
        pending_key=pending_key,
        organization=normalized_org,
        tenant_id=trimmed_tenant_id,
        client_id=trimmed_client_id,
        client_secret=trimmed_client_secret,
    )
    state = create_ado_oauth_state(
        team_id=team_id,
        user_id=user_id,
        pending_key=pending_key,
    )
    redirect_uri = ado_oauth_redirect_uri()
    url = build_ado_authorize_url(
        tenant_id=trimmed_tenant_id,
        client_id=trimmed_client_id,
        redirect_uri=redirect_uri,
        state=state,
    )
    return AdoOAuthAuthorizeUrlResponse(url=url)


async def complete_ado_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    team_id, user_id, pending_key = verify_ado_oauth_state(state)
    pending = await consume_pending_ado_oauth(pending_key)
    if pending is None:
        msg = "Azure DevOps OAuth session expired or not found"
        raise ValueError(msg)

    redirect_uri = ado_oauth_redirect_uri()
    tokens = await exchange_ado_authorization_code(
        tenant_id=pending["tenant_id"],
        client_id=pending["client_id"],
        client_secret=pending["client_secret"],
        code=code,
        redirect_uri=redirect_uri,
    )
    await validate_ado_organization(pending["organization"], tokens.access_token)
    user = await get_ado_current_user(tokens.access_token)

    repo = GitProviderConnectionRepository(conn)
    await repo.revoke_active_for_team_provider(
        team_id=team_id,
        git_provider="azure-devops",
        instance_url=pending["organization"],
        auth_type="oauth",
    )
    row = await repo.create(
        team_id=team_id,
        git_provider="azure-devops",
        instance_url=pending["organization"],
        auth_type="oauth",
        secrets={
            "client_id": pending["client_id"],
            "client_secret": pending["client_secret"],
            "tenant_id": pending["tenant_id"],
            "access_token": tokens.access_token,
            "refresh_token": tokens.refresh_token,
            "expires_at": str(tokens.expires_at),
        },
        external_account_id=user.username,
        connected_by_user_id=user_id,
    )
    prime_ado_oauth_token_cache(
        row.id,
        access_token=tokens.access_token,
        expires_at=tokens.expires_at,
    )
    provider = get_git_connection_provider(row)
    result = await provider.validate_connection(row)
    if not result.ok:
        await conn.execute(
            "DELETE FROM git_provider_connections WHERE id = $1",
            row.id,
        )
        clear_ado_oauth_token_cache(row.id)
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)

    logger.info(
        "Created Azure DevOps OAuth connection %s for team %s org %s",
        row.id,
        team_id,
        pending["organization"],
    )
    return await to_git_connection_response(conn, row)


async def build_bitbucket_oauth_authorize_url(
    conn,
    team_id: UUID,
    *,
    user_id: UUID,
    workspace: str,
    client_id: str,
    client_secret: str,
) -> BitbucketOAuthAuthorizeUrlResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)

    normalized_workspace = normalize_bitbucket_workspace(workspace)
    trimmed_client_id = client_id.strip()
    trimmed_client_secret = client_secret.strip()
    if not trimmed_client_id or not trimmed_client_secret:
        msg = "client_id and client_secret are required"
        raise ValueError(msg)

    pending_key = new_bitbucket_pending_key()
    await store_pending_bitbucket_oauth(
        pending_key=pending_key,
        workspace=normalized_workspace,
        client_id=trimmed_client_id,
        client_secret=trimmed_client_secret,
    )
    state = create_bitbucket_oauth_state(
        team_id=team_id,
        user_id=user_id,
        pending_key=pending_key,
    )
    redirect_uri = bitbucket_oauth_redirect_uri()
    url = build_bitbucket_authorize_url(
        client_id=trimmed_client_id,
        redirect_uri=redirect_uri,
        state=state,
    )
    return BitbucketOAuthAuthorizeUrlResponse(url=url)


async def complete_bitbucket_oauth_connection(
    conn,
    *,
    code: str,
    state: str,
) -> GitConnectionResponse:
    team_id, user_id, pending_key = verify_bitbucket_oauth_state(state)
    pending = await consume_pending_bitbucket_oauth(pending_key)
    if pending is None:
        msg = "Bitbucket OAuth session expired or not found"
        raise ValueError(msg)

    tokens = await exchange_bitbucket_authorization_code(
        client_id=pending["client_id"],
        client_secret=pending["client_secret"],
        code=code,
        redirect_uri=bitbucket_oauth_redirect_uri(),
    )
    await validate_bitbucket_workspace_access(tokens.access_token, pending["workspace"])
    user = await get_bitbucket_current_user(tokens.access_token)

    repo = GitProviderConnectionRepository(conn)
    await repo.revoke_active_for_team_provider(
        team_id=team_id,
        git_provider="bitbucket",
        instance_url=pending["workspace"],
        auth_type="oauth",
    )
    row = await repo.create(
        team_id=team_id,
        git_provider="bitbucket",
        instance_url=pending["workspace"],
        auth_type="oauth",
        secrets={
            "client_id": pending["client_id"],
            "client_secret": pending["client_secret"],
            "access_token": tokens.access_token,
            "refresh_token": tokens.refresh_token,
            "expires_at": str(tokens.expires_at),
        },
        external_account_id=user.username,
        connected_by_user_id=user_id,
    )
    prime_bitbucket_oauth_token_cache(
        row.id,
        access_token=tokens.access_token,
        expires_at=tokens.expires_at,
    )
    provider = get_git_connection_provider(row)
    result = await provider.validate_connection(row)
    if not result.ok:
        await conn.execute(
            "DELETE FROM git_provider_connections WHERE id = $1",
            row.id,
        )
        clear_bitbucket_oauth_token_cache(row.id)
        logger.warning(
            "Bitbucket OAuth connection validation failed for team %s workspace %s: %s",
            team_id,
            pending["workspace"],
            result.message,
        )
        from app.services.git_credential_validation import GitCredentialValidationError

        raise GitCredentialValidationError(result)

    logger.info(
        "Created Bitbucket OAuth connection %s for team %s workspace %s",
        row.id,
        team_id,
        pending["workspace"],
    )
    return await to_git_connection_response(conn, row)
