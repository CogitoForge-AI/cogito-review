import logging
from uuid import UUID

from coreview_shared.git.azure_devops import parse_repo_full_name
from coreview_shared.git.capabilities import CredentialMethod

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
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_connections import connection_status
from app.services.git_credential_validation import (
    GitCredentialValidationError,
    validate_repo_integration_credentials,
)
from app.services.git_credentials import get_active_connection_for_team
from app.services.git_webhook_strategy import (
    AdoWebhookProvisionError,
    BitbucketWebhookProvisionError,
    GitLabWebhookProvisionError,
    apply_webhook_auto_provision,
    build_webhook_url,
    plan_webhook_on_create,
)
from app.services.llm_validation import llm_provider_name, validate_llm_provider_for_org
from app.services.repo_pat_credentials import (
    validate_pat_credentials,
    validate_repo_create_payload,
)

logger = logging.getLogger(__name__)


async def to_repo_integration_response(
    conn,
    row: RepoIntegrationRow,
) -> RepoIntegrationResponse:
    llm_name = await llm_provider_name(conn, row.llm_provider_id)
    connection = None
    if row.connection_id is not None:
        connection = await GitProviderConnectionRepository(conn).get(row.connection_id)
    if row.credential_method == CredentialMethod.PAT:
        status = None
    else:
        status = "missing" if connection is None else connection_status(connection)
    connection_auth_type = connection.auth_type if connection is not None else ""
    github_webhook_configured = (
        connection_auth_type == "app"
        if row.git_provider == "github"
        and row.credential_method == CredentialMethod.CONNECTION
        else bool(row.github_webhook_secret)
    )
    return RepoIntegrationResponse(
        id=row.id,
        team_id=row.team_id,
        connection_id=row.connection_id,
        credential_method=row.credential_method,  # type: ignore[arg-type]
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
        webhook_url=build_webhook_url(row, connection=connection),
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

    credential_method = validate_repo_create_payload(payload)
    connection = None
    if credential_method == CredentialMethod.CONNECTION:
        connection = await get_active_connection_for_team(
            conn,
            team_id=team_id,
            connection_id=payload.connection_id,  # type: ignore[arg-type]
        )
        if connection.git_provider != payload.git_provider:
            msg = "Git connection provider does not match repository integration"
            raise ValueError(msg)
        provider = get_git_connection_provider(connection)
        result = await provider.validate_connection(
            connection,
            repo_full_name=payload.repo_full_name.strip(),
        )
        if not result.ok:
            raise GitCredentialValidationError(result)
    else:
        result = await validate_pat_credentials(
            git_provider=payload.git_provider,
            token=payload.token,
            repo_full_name=payload.repo_full_name,
            gitlab_base_url=payload.gitlab_base_url,
            bitbucket_dc_base_url=payload.bitbucket_dc_base_url,
            ado_organization=payload.ado_organization,
            ado_project=payload.ado_project,
        )
        if not result.ok:
            raise GitCredentialValidationError(result)

    repo = RepoIntegrationRepository(conn)
    ado_organization, ado_project = _infer_ado_org_project(
        payload.git_provider,
        payload.repo_full_name,
    )
    if payload.ado_organization.strip():
        ado_organization = payload.ado_organization.strip()
    if payload.ado_project.strip():
        ado_project = payload.ado_project.strip()

    gitlab_base_url = payload.gitlab_base_url.strip()
    if (
        not gitlab_base_url
        and connection is not None
        and connection.git_provider == "gitlab"
    ):
        gitlab_base_url = connection.instance_url

    webhook_plan = plan_webhook_on_create(
        git_provider=payload.git_provider,
        credential_method=credential_method,
        connection=connection,
        repo_full_name=payload.repo_full_name,
        github_webhook_secret=payload.github_webhook_secret,
        gitlab_webhook_secret=payload.gitlab_webhook_secret,
        ado_webhook_username=payload.ado_webhook_username,
        ado_webhook_password=payload.ado_webhook_password,
        bitbucket_webhook_secret=payload.bitbucket_webhook_secret,
        bitbucket_dc_webhook_username=payload.bitbucket_dc_webhook_username,
        bitbucket_dc_webhook_password=payload.bitbucket_dc_webhook_password,
    )

    row = await repo.create(
        team_id=team_id,
        credential_method=credential_method,
        connection_id=payload.connection_id,
        token=payload.token if credential_method == CredentialMethod.PAT else "",
        external_repo_id=payload.external_repo_id,
        name=payload.name or _default_repo_name(payload.repo_full_name),
        git_provider=payload.git_provider,
        repo_full_name=payload.repo_full_name,
        github_webhook_secret=webhook_plan.github_webhook_secret,
        system_prompt=payload.system_prompt,
        enabled=payload.enabled,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_webhook_username=webhook_plan.ado_webhook_username,
        ado_webhook_password=webhook_plan.ado_webhook_password,
        gitlab_base_url=gitlab_base_url,
        gitlab_webhook_secret=webhook_plan.gitlab_webhook_secret,
        bitbucket_webhook_secret=webhook_plan.bitbucket_webhook_secret,
        bitbucket_dc_base_url=payload.bitbucket_dc_base_url.strip(),
        bitbucket_dc_webhook_username=webhook_plan.bitbucket_dc_webhook_username,
        bitbucket_dc_webhook_password=webhook_plan.bitbucket_dc_webhook_password,
        llm_provider_id=payload.llm_provider_id,
    )

    if webhook_plan.auto_provision and connection is not None:
        try:
            updates = await apply_webhook_auto_provision(
                conn,
                integration=row,
                connection=connection,
                gitlab_base_url=gitlab_base_url,
                plan=webhook_plan,
            )
        except (
            GitLabWebhookProvisionError,
            AdoWebhookProvisionError,
            BitbucketWebhookProvisionError,
        ):
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            raise
        except Exception as exc:
            await delete_repo_integration(conn, row.id, skip_hook_cleanup=True)
            msg = "Unexpected error while configuring repository webhook."
            raise ValueError(msg) from exc
        if updates:
            row = await repo.update(row.id, **updates)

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

    if payload.token is not None:
        if current.credential_method != CredentialMethod.PAT:
            msg = "token updates are only supported for PAT repository integrations"
            raise ValueError(msg)
        if payload.token.strip():
            result = await validate_pat_credentials(
                git_provider=git_provider,
                token=payload.token,
                repo_full_name=repo_full_name,
                gitlab_base_url=data.get("gitlab_base_url", current.gitlab_base_url),
                bitbucket_dc_base_url=data.get(
                    "bitbucket_dc_base_url", current.bitbucket_dc_base_url
                ),
                ado_organization=data.get("ado_organization", current.ado_organization),
                ado_project=data.get("ado_project", current.ado_project),
            )
            if not result.ok:
                raise GitCredentialValidationError(result)

    if (
        payload.connection_id is not None
        or payload.git_provider is not None
        or payload.repo_full_name is not None
    ) and current.credential_method == CredentialMethod.CONNECTION:
        connection_id = data.get("connection_id", current.connection_id)
        if connection_id is None:
            msg = (
                "connection_id is required for connection-based repository integration"
            )
            raise ValueError(msg)
        await validate_repo_integration_credentials(
            conn,
            integration=current,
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
    clear_token = "token" in data and data["token"] == ""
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
        token=data.get("token"),
        clear_token=clear_token,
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
    if (
        not skip_hook_cleanup
        and current.ado_service_hook_ids
        and current.connection_id is not None
    ):
        connection = await GitProviderConnectionRepository(conn).get(
            current.connection_id
        )
        if connection is not None:
            from app.services.ado_webhook_provisioning import cleanup_ado_service_hooks

            await cleanup_ado_service_hooks(
                conn,
                connection=connection,
                subscription_ids=current.ado_service_hook_ids,
            )
    await repo.delete(integration_id)
    logger.info("Deleted repo integration %s", integration_id)


def _default_repo_name(repo_full_name: str) -> str:
    return repo_full_name.strip() or "All repositories"
