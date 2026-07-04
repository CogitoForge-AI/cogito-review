from __future__ import annotations

from uuid import UUID

from coreview_shared.git.azure_devops import parse_repo_full_name
from coreview_shared.git.models import GitConfigValidationResult

from app.config import ReviewRuntimeConfig
from app.providers.factory import build_git_provider
from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.schemas.repo_integration import RepoIntegrationValidate
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import (
    get_active_connection_for_team,
    resolve_git_credentials,
)


class GitCredentialValidationError(ValueError):
    def __init__(self, result: GitConfigValidationResult) -> None:
        self.result = result
        super().__init__(result.message or "Git credential validation failed")


def _infer_ado_org_project(git_provider: str, repo_full_name: str) -> tuple[str, str]:
    if git_provider != "azure-devops":
        return "", ""
    trimmed = repo_full_name.strip()
    if not trimmed:
        return "", ""
    organization, project, _repo = parse_repo_full_name(trimmed)
    return organization, project


def _runtime_from_credentials(
    *,
    git_provider: str,
    credentials,
    repo_integration: RepoIntegrationRow | None = None,
) -> ReviewRuntimeConfig:
    ado_organization = ""
    ado_project = ""
    if repo_integration is not None:
        ado_organization = repo_integration.ado_organization
        ado_project = repo_integration.ado_project
    gitlab_base_url = credentials.gitlab_base_url
    bitbucket_dc_base_url = credentials.bitbucket_dc_base_url
    if repo_integration is not None:
        if repo_integration.gitlab_base_url.strip():
            gitlab_base_url = repo_integration.gitlab_base_url.strip()
        if repo_integration.bitbucket_dc_base_url.strip():
            bitbucket_dc_base_url = repo_integration.bitbucket_dc_base_url.strip()
    return ReviewRuntimeConfig(
        git_provider=git_provider,
        github_webhook_secret=repo_integration.github_webhook_secret
        if repo_integration
        else "",
        github_token=credentials.github_token,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_pat=credentials.ado_pat,
        ado_use_bearer=credentials.ado_use_bearer,
        gitlab_base_url=gitlab_base_url,
        gitlab_token=credentials.gitlab_token,
        bitbucket_token=credentials.bitbucket_token,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_token=credentials.bitbucket_dc_token,
        llm_provider_id="",
        llm_base_url="",
        llm_api_token="",
        llm_model="",
    )


async def validate_git_credentials_for_integration(
    conn,
    *,
    team_id: UUID,
    connection_id: UUID,
    repo_full_name: str,
) -> GitConfigValidationResult:
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=connection_id,
    )
    provider = get_git_connection_provider(connection)
    result = await provider.validate_connection(
        connection,
        repo_full_name=repo_full_name.strip(),
    )
    if not result.ok:
        raise GitCredentialValidationError(result)
    return result


async def validate_repo_integration_credentials(
    conn,
    *,
    integration: RepoIntegrationRow,
    repo_full_name: str | None = None,
) -> GitConfigValidationResult:
    credentials = await resolve_git_credentials(conn, integration)
    runtime = _runtime_from_credentials(
        git_provider=integration.git_provider,
        credentials=credentials,
        repo_integration=integration,
    )
    git = build_git_provider(runtime)
    target_repo = (
        repo_full_name.strip()
        if repo_full_name is not None
        else integration.repo_full_name.strip()
    )
    result = await git.validate_git_config(target_repo)
    if not result.ok:
        raise GitCredentialValidationError(result)
    return result


async def validate_repo_integration_payload(
    conn,
    *,
    team_id: UUID,
    payload: RepoIntegrationValidate,
) -> GitConfigValidationResult:
    if payload.integration_id is not None:
        integration = await RepoIntegrationRepository(conn).get(payload.integration_id)
        if integration is None or integration.team_id != team_id:
            msg = "repo integration not found"
            raise ValueError(msg)
        return await validate_repo_integration_credentials(
            conn,
            integration=integration,
            repo_full_name=payload.repo_full_name or None,
        )
    if payload.connection_id is None:
        msg = "connection_id is required"
        raise ValueError(msg)
    return await validate_git_credentials_for_integration(
        conn,
        team_id=team_id,
        connection_id=payload.connection_id,
        repo_full_name=payload.repo_full_name,
    )
