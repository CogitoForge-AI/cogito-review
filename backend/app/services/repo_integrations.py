import logging
from uuid import UUID

from coreview_shared.git.azure_devops import parse_repo_full_name

from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.repositories.teams import TeamRepository
from app.schemas.repo_integration import (
    OrgRepositoryListResponse,
    OrgRepositoryResponse,
    RepoIntegrationCreate,
    RepoIntegrationListResponse,
    RepoIntegrationResponse,
    RepoIntegrationUpdate,
)
from app.services.ado_webhook_provisioning import (
    AdoWebhookProvisionError,
    ado_oauth_webhook_auto_provision_enabled,
    cleanup_ado_service_hooks,
    provision_ado_service_hooks,
)
from app.services.bitbucket_webhook_provisioning import (
    BitbucketWebhookProvisionError,
    bitbucket_oauth_webhook_auto_provision_enabled,
    provision_bitbucket_repo_webhook,
)
from app.services.git_connections import connection_status
from app.services.git_credential_validation import (
    validate_git_credentials_for_integration,
)
from app.services.git_credentials import get_active_connection_for_team
from app.services.gitlab_webhook_provisioning import (
    GitLabWebhookProvisionError,
    gitlab_oauth_webhook_auto_provision_enabled,
    provision_gitlab_project_webhook,
)
from app.services.llm_validation import llm_provider_name, validate_llm_provider_for_org

logger = logging.getLogger(__name__)


def build_webhook_url(
    integration: RepoIntegrationRow,
    *,
    connection_auth_type: str = "",
) -> str:
    if integration.git_provider == "github" and connection_auth_type == "app":
        return "/api/v1/webhooks/github/app"
    provider_paths = {
        "azure-devops": "azure-devops",
        "gitlab": "gitlab",
        "bitbucket": "bitbucket",
        "bitbucket-dc": "bitbucket-dc",
    }
    provider_path = provider_paths.get(integration.git_provider, "github")
    return f"/api/v1/webhooks/{provider_path}/{integration.id}"


async def to_repo_integration_response(
    conn,
    row: RepoIntegrationRow,
) -> RepoIntegrationResponse:
    llm_name = await llm_provider_name(conn, row.llm_provider_id)
    connection = await GitProviderConnectionRepository(conn).get(row.connection_id)
    connection_auth_type = connection.auth_type if connection is not None else ""
    status = "missing" if connection is None else connection_status(connection)
    github_webhook_configured = (
        connection_auth_type == "app"
        if row.git_provider == "github"
        else bool(row.github_webhook_secret)
    )
    return RepoIntegrationResponse(
        id=row.id,
        team_id=row.team_id,
        connection_id=row.connection_id,
        external_repo_id=row.external_repo_id,
        name=row.name,
        git_provider=row.git_provider,
        repo_full_name=row.repo_full_name,
        llm_provider_id=row.llm_provider_id,
        llm_provider_name=llm_name,
        system_prompt=row.system_prompt,
        enabled=row.enabled,
        connection_status=status,
        github_webhook_secret_configured=github_webhook_configured,
        ado_organization=row.ado_organization,
        ado_project=row.ado_project,
        ado_webhook_configured=bool(
            row.ado_webhook_username and row.ado_webhook_password
        ),
        gitlab_base_url=row.gitlab_base_url,
        gitlab_webhook_secret_configured=bool(row.gitlab_webhook_secret),
        bitbucket_webhook_secret_configured=bool(row.bitbucket_webhook_secret),
        bitbucket_dc_base_url=row.bitbucket_dc_base_url,
        bitbucket_dc_webhook_configured=bool(
            row.bitbucket_dc_webhook_username and row.bitbucket_dc_webhook_password
        ),
        webhook_url=build_webhook_url(
            row,
            connection_auth_type=connection_auth_type,
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def list_repo_integrations_for_team_paginated(
    conn,
    team_id: UUID,
    *,
    search: str | None,
    enabled: bool | None,
    limit: int,
    offset: int,
) -> RepoIntegrationListResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)
    repo = RepoIntegrationRepository(conn)
    query = (search or "").strip()
    rows = await repo.list_for_team_paginated(
        team_id,
        search=query,
        enabled=enabled,
        limit=limit,
        offset=offset,
    )
    total = await repo.count_for_team(
        team_id,
        search=query,
        enabled=enabled,
    )
    items = [await to_repo_integration_response(conn, row) for row in rows]
    return RepoIntegrationListResponse(items=items, total=total)


async def list_repo_integrations_for_teams_paginated(
    conn,
    team_ids: list[UUID],
    *,
    search: str | None,
    filter_team_ids: list[UUID] | None,
    enabled: bool | None,
    git_provider: str | None,
    limit: int,
    offset: int,
) -> OrgRepositoryListResponse:
    if not team_ids:
        return OrgRepositoryListResponse(items=[], total=0)
    repo = RepoIntegrationRepository(conn)
    query = (search or "").strip()
    rows = await repo.list_for_teams_paginated(
        team_ids,
        search=query,
        filter_team_ids=filter_team_ids,
        enabled=enabled,
        git_provider=git_provider,
        limit=limit,
        offset=offset,
    )
    total = await repo.count_for_teams(
        team_ids,
        search=query,
        filter_team_ids=filter_team_ids,
        enabled=enabled,
        git_provider=git_provider,
    )
    results: list[OrgRepositoryResponse] = []
    for row, _team_id, team_name in rows:
        base = await to_repo_integration_response(conn, row)
        results.append(
            OrgRepositoryResponse(
                **base.model_dump(),
                team_name=team_name,
            )
        )
    return OrgRepositoryListResponse(items=results, total=total)


async def get_repo_integration(
    conn,
    integration_id: UUID,
) -> RepoIntegrationResponse:
    row = await RepoIntegrationRepository(conn).get(integration_id)
    if row is None:
        msg = "repo integration not found"
        raise ValueError(msg)
    return await to_repo_integration_response(conn, row)


def _infer_ado_org_project(git_provider: str, repo_full_name: str) -> tuple[str, str]:
    if git_provider != "azure-devops":
        return "", ""
    trimmed = repo_full_name.strip()
    if not trimmed:
        return "", ""
    organization, project, _repo = parse_repo_full_name(trimmed)
    return organization, project


async def _validate_connection_for_repo(
    conn,
    *,
    team_id: UUID,
    connection_id: UUID,
    git_provider: str,
    repo_full_name: str,
) -> None:
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    if connection.git_provider != git_provider:
        msg = "Git connection provider does not match repository integration"
        raise ValueError(msg)
    await validate_git_credentials_for_integration(
        conn,
        team_id=team_id,
        connection_id=connection_id,
        repo_full_name=repo_full_name,
    )


def _validate_gitlab_webhook_on_create(
    connection,
    *,
    git_provider: str,
    repo_full_name: str,
    gitlab_webhook_secret: str,
) -> bool:
    if git_provider != "gitlab":
        return False

    auto_provision = gitlab_oauth_webhook_auto_provision_enabled(connection)
    trimmed_secret = gitlab_webhook_secret.strip()

    if connection.auth_type == "oauth":
        if auto_provision:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure a GitLab project webhook."
                )
                raise ValueError(msg)
            return True
        return False

    if not trimmed_secret:
        msg = "Webhook signing token is required for GitLab PAT connections."
        raise ValueError(msg)
    return False


def _validate_ado_webhook_on_create(
    connection,
    *,
    git_provider: str,
    repo_full_name: str,
    ado_webhook_username: str,
    ado_webhook_password: str,
) -> bool:
    if git_provider != "azure-devops":
        return False

    auto_provision = ado_oauth_webhook_auto_provision_enabled(connection)
    if connection.auth_type == "oauth":
        if auto_provision:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure Azure DevOps "
                    "service hooks."
                )
                raise ValueError(msg)
            return True
        return False

    if not ado_webhook_username.strip() or not ado_webhook_password.strip():
        msg = (
            "Webhook username and password are required for Azure DevOps PAT "
            "connections."
        )
        raise ValueError(msg)
    return False


def _validate_bitbucket_webhook_on_create(
    connection,
    *,
    git_provider: str,
    repo_full_name: str,
    bitbucket_webhook_secret: str,
) -> bool:
    if git_provider != "bitbucket":
        return False

    auto_provision = bitbucket_oauth_webhook_auto_provision_enabled(connection)
    trimmed_secret = bitbucket_webhook_secret.strip()

    if connection.auth_type == "oauth":
        if auto_provision:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure a Bitbucket "
                    "repository webhook."
                )
                raise ValueError(msg)
            return True
        return False

    if not trimmed_secret:
        msg = "Webhook secret is required for Bitbucket App Password connections."
        raise ValueError(msg)
    return False


async def create_repo_integration(
    conn,
    team_id: UUID,
    payload: RepoIntegrationCreate,
) -> RepoIntegrationResponse:
    team = await TeamRepository(conn).get(team_id)
    if team is None:
        msg = "team not found"
        raise ValueError(msg)
    await validate_llm_provider_for_org(conn, payload.llm_provider_id)
    await _validate_connection_for_repo(
        conn,
        team_id=team_id,
        connection_id=payload.connection_id,
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
    )
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=payload.connection_id,
    )
    repo = RepoIntegrationRepository(conn)
    ado_organization, ado_project = _infer_ado_org_project(
        payload.git_provider,
        payload.repo_full_name,
    )
    gitlab_base_url = payload.gitlab_base_url.strip()
    if not gitlab_base_url and connection.git_provider == "gitlab":
        gitlab_base_url = connection.instance_url
    bitbucket_dc_base_url = payload.bitbucket_dc_base_url.strip()
    if not bitbucket_dc_base_url and connection.git_provider == "bitbucket-dc":
        bitbucket_dc_base_url = connection.instance_url

    auto_provision_gitlab_webhook = _validate_gitlab_webhook_on_create(
        connection,
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
        gitlab_webhook_secret=payload.gitlab_webhook_secret,
    )

    gitlab_webhook_secret = (
        "" if auto_provision_gitlab_webhook else payload.gitlab_webhook_secret.strip()
    )

    auto_provision_ado_webhook = _validate_ado_webhook_on_create(
        connection,
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
        ado_webhook_username=payload.ado_webhook_username,
        ado_webhook_password=payload.ado_webhook_password,
    )
    ado_webhook_username = (
        "" if auto_provision_ado_webhook else payload.ado_webhook_username.strip()
    )
    ado_webhook_password = (
        "" if auto_provision_ado_webhook else payload.ado_webhook_password.strip()
    )

    auto_provision_bitbucket_webhook = _validate_bitbucket_webhook_on_create(
        connection,
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
        bitbucket_webhook_secret=payload.bitbucket_webhook_secret,
    )
    bitbucket_webhook_secret = (
        ""
        if auto_provision_bitbucket_webhook
        else payload.bitbucket_webhook_secret.strip()
    )

    row = await repo.create(
        team_id=team_id,
        connection_id=payload.connection_id,
        external_repo_id=payload.external_repo_id,
        name=payload.name or _default_repo_name(payload.repo_full_name),
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
        github_webhook_secret=payload.github_webhook_secret,
        system_prompt=payload.system_prompt,
        enabled=payload.enabled,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_webhook_username=ado_webhook_username,
        ado_webhook_password=ado_webhook_password,
        gitlab_base_url=gitlab_base_url,
        gitlab_webhook_secret=gitlab_webhook_secret,
        bitbucket_webhook_secret=bitbucket_webhook_secret,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_webhook_username=payload.bitbucket_dc_webhook_username,
        bitbucket_dc_webhook_password=payload.bitbucket_dc_webhook_password,
        llm_provider_id=payload.llm_provider_id,
    )
    if auto_provision_gitlab_webhook:
        try:
            signing_token = await provision_gitlab_project_webhook(
                conn,
                connection=connection,
                instance_url=gitlab_base_url,
                repo_full_name=payload.repo_full_name,
                integration_id=row.id,
            )
        except GitLabWebhookProvisionError:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            raise
        except Exception as exc:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            msg = "Unexpected error while configuring the GitLab project webhook."
            raise GitLabWebhookProvisionError(
                msg,
                error_code="gitlab_webhook_provision_failed",
                details={"provider": "gitlab", "reason": str(exc)},
            ) from exc
        row = await repo.update(
            row.id,
            gitlab_webhook_secret=signing_token,
        )
        if row is None:
            msg = "failed to persist GitLab webhook secret"
            raise RuntimeError(msg)

    if auto_provision_ado_webhook:
        try:
            username, password, subscription_ids = await provision_ado_service_hooks(
                conn,
                connection=connection,
                repo_full_name=payload.repo_full_name,
                integration_id=row.id,
            )
        except AdoWebhookProvisionError:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            raise
        except Exception as exc:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            msg = "Unexpected error while configuring Azure DevOps service hooks."
            raise AdoWebhookProvisionError(
                msg,
                error_code="ado_webhook_provision_failed",
                details={"provider": "azure-devops", "reason": str(exc)},
            ) from exc
        row = await repo.update(
            row.id,
            ado_webhook_username=username,
            ado_webhook_password=password,
            ado_service_hook_ids=subscription_ids,
        )
        if row is None:
            msg = "failed to persist Azure DevOps webhook credentials"
            raise RuntimeError(msg)

    if auto_provision_bitbucket_webhook:
        try:
            webhook_secret = await provision_bitbucket_repo_webhook(
                conn,
                connection=connection,
                repo_full_name=payload.repo_full_name,
                integration_id=row.id,
            )
        except BitbucketWebhookProvisionError:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            raise
        except Exception as exc:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            msg = "Unexpected error while configuring the Bitbucket repository webhook."
            raise BitbucketWebhookProvisionError(
                msg,
                error_code="bitbucket_webhook_provision_failed",
                details={"provider": "bitbucket", "reason": str(exc)},
            ) from exc
        row = await repo.update(
            row.id,
            bitbucket_webhook_secret=webhook_secret,
        )
        if row is None:
            msg = "failed to persist Bitbucket webhook secret"
            raise RuntimeError(msg)

    logger.info("Created repo integration %s", row.repo_full_name or "*")
    return await to_repo_integration_response(conn, row)


async def update_repo_integration(
    conn,
    integration_id: UUID,
    payload: RepoIntegrationUpdate,
) -> RepoIntegrationResponse:
    repo = RepoIntegrationRepository(conn)
    current = await repo.get(integration_id)
    if current is None:
        msg = "repo integration not found"
        raise ValueError(msg)
    data = payload.model_dump(exclude_unset=True)
    if payload.llm_provider_id is not None:
        await validate_llm_provider_for_org(conn, payload.llm_provider_id)

    git_provider = data.get("git_provider", current.git_provider)
    repo_full_name = data.get("repo_full_name", current.repo_full_name)
    connection_id = data.get("connection_id", current.connection_id)
    if (
        payload.connection_id is not None
        or payload.git_provider is not None
        or payload.repo_full_name is not None
    ):
        await _validate_connection_for_repo(
            conn,
            team_id=current.team_id,
            connection_id=connection_id,
            git_provider=git_provider,
            repo_full_name=repo_full_name,
        )

    ado_organization, ado_project = _infer_ado_org_project(
        git_provider,
        repo_full_name,
    )
    clear_webhook_secret = (
        "github_webhook_secret" in data and data["github_webhook_secret"] == ""
    )
    clear_ado_webhook_password = (
        "ado_webhook_password" in data and data["ado_webhook_password"] == ""
    )
    clear_gitlab_webhook_secret = (
        "gitlab_webhook_secret" in data and data["gitlab_webhook_secret"] == ""
    )
    clear_bitbucket_webhook_secret = (
        "bitbucket_webhook_secret" in data and data["bitbucket_webhook_secret"] == ""
    )
    clear_bitbucket_dc_webhook_password = (
        "bitbucket_dc_webhook_password" in data
        and data["bitbucket_dc_webhook_password"] == ""
    )
    row = await repo.update(
        integration_id,
        connection_id=data.get("connection_id"),
        external_repo_id=data.get("external_repo_id"),
        name=data.get("name"),
        git_provider=data.get("git_provider"),
        repo_full_name=data.get("repo_full_name"),
        github_webhook_secret=data.get("github_webhook_secret"),
        system_prompt=data.get("system_prompt"),
        enabled=data.get("enabled"),
        clear_webhook_secret=clear_webhook_secret,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_webhook_username=data.get("ado_webhook_username"),
        ado_webhook_password=data.get("ado_webhook_password"),
        clear_ado_webhook_password=clear_ado_webhook_password,
        gitlab_base_url=data.get("gitlab_base_url"),
        gitlab_webhook_secret=data.get("gitlab_webhook_secret"),
        clear_gitlab_webhook_secret=clear_gitlab_webhook_secret,
        bitbucket_webhook_secret=data.get("bitbucket_webhook_secret"),
        clear_bitbucket_webhook_secret=clear_bitbucket_webhook_secret,
        bitbucket_dc_base_url=data.get("bitbucket_dc_base_url"),
        bitbucket_dc_webhook_username=data.get("bitbucket_dc_webhook_username"),
        bitbucket_dc_webhook_password=data.get("bitbucket_dc_webhook_password"),
        clear_bitbucket_dc_webhook_password=clear_bitbucket_dc_webhook_password,
        llm_provider_id=data.get("llm_provider_id"),
        clear_llm_provider_id=payload.clear_llm_provider_id,
    )
    logger.info("Updated repo integration %s", row.repo_full_name or "*")
    return await to_repo_integration_response(conn, row)


async def delete_repo_integration(
    conn,
    integration_id: UUID,
    *,
    skip_hook_cleanup: bool = False,
) -> None:
    repo = RepoIntegrationRepository(conn)
    current = await repo.get(integration_id)
    if current is None:
        return
    if not skip_hook_cleanup and current.ado_service_hook_ids:
        connection = await GitProviderConnectionRepository(conn).get(
            current.connection_id
        )
        if connection is not None:
            await cleanup_ado_service_hooks(
                conn,
                connection=connection,
                subscription_ids=current.ado_service_hook_ids,
            )
    await repo.delete(integration_id)
    logger.info("Deleted repo integration %s", integration_id)


def _default_repo_name(repo_full_name: str) -> str:
    return repo_full_name.strip() or "All repositories"
