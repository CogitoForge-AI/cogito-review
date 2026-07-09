from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from coreview_shared.git.capabilities import CredentialMethod

from app.config import ReviewRuntimeConfig
from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.repo_integrations import RepoIntegrationRow
from app.services.github_app_tokens import get_cached_installation_token


@dataclass(frozen=True, slots=True)
class GitAccessToken:
    git_provider: str
    token: str
    auth_scheme: Literal["bearer", "basic", "installation"] = "bearer"
    instance_ref: str = ""


@dataclass(frozen=True, slots=True)
class ResolvedGitCredentials:
    github_token: str = ""
    gitlab_token: str = ""
    gitlab_base_url: str = ""
    ado_pat: str = ""
    ado_use_bearer: bool = False
    bitbucket_token: str = ""
    bitbucket_dc_token: str = ""
    bitbucket_dc_base_url: str = ""


def _pat_instance_ref(integration: RepoIntegrationRow) -> str:
    provider = integration.git_provider
    if provider == "gitlab":
        return integration.gitlab_base_url.strip()
    if provider == "azure-devops":
        return integration.ado_organization.strip()
    if provider == "bitbucket-dc":
        return integration.bitbucket_dc_base_url.strip()
    return ""


def map_pat_to_access_token(integration: RepoIntegrationRow) -> GitAccessToken:
    token = integration.decrypted_token()
    if not token:
        msg = "PAT token is required for repository integration"
        raise ValueError(msg)
    provider = integration.git_provider
    if provider == "azure-devops":
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="basic",
            instance_ref=_pat_instance_ref(integration),
        )
    return GitAccessToken(
        git_provider=provider,
        token=token,
        auth_scheme="bearer",
        instance_ref=_pat_instance_ref(integration),
    )


async def map_connection_to_access_token(
    connection: GitProviderConnectionRow,
    *,
    conn=None,
) -> GitAccessToken:
    provider = connection.git_provider
    instance_ref = connection.instance_url.strip()
    if provider == "github" and connection.auth_type == "app":
        token = await get_cached_installation_token(connection.installation_id)
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="installation",
            instance_ref="",
        )
    if provider == "github" and connection.auth_type == "oauth":
        from app.services.github_oauth_tokens import get_github_oauth_access_token

        token = await get_github_oauth_access_token(conn, connection)
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="bearer",
            instance_ref="",
        )
    if provider == "gitlab" and connection.auth_type == "oauth":
        from app.services.gitlab_oauth_tokens import get_gitlab_oauth_access_token

        token = await get_gitlab_oauth_access_token(conn, connection)
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="bearer",
            instance_ref=instance_ref,
        )
    if provider == "azure-devops" and connection.auth_type == "oauth":
        from app.services.ado_oauth_tokens import get_ado_oauth_access_token

        token = await get_ado_oauth_access_token(conn, connection)
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="bearer",
            instance_ref=instance_ref,
        )
    if provider == "bitbucket" and connection.auth_type == "oauth":
        from app.services.bitbucket_oauth_tokens import get_bitbucket_oauth_access_token

        token = await get_bitbucket_oauth_access_token(conn, connection)
        return GitAccessToken(
            git_provider=provider,
            token=token,
            auth_scheme="bearer",
            instance_ref=instance_ref,
        )
    msg = (
        f"Unsupported git connection for credentials: {provider}/{connection.auth_type}"
    )
    raise ValueError(msg)


def access_token_to_credentials(access: GitAccessToken) -> ResolvedGitCredentials:
    provider = access.git_provider
    if provider == "github":
        return ResolvedGitCredentials(github_token=access.token)
    if provider == "gitlab":
        return ResolvedGitCredentials(
            gitlab_token=access.token,
            gitlab_base_url=access.instance_ref,
        )
    if provider == "azure-devops":
        return ResolvedGitCredentials(
            ado_pat=access.token,
            ado_use_bearer=access.auth_scheme == "bearer",
        )
    if provider == "bitbucket":
        return ResolvedGitCredentials(bitbucket_token=access.token)
    if provider == "bitbucket-dc":
        return ResolvedGitCredentials(
            bitbucket_dc_token=access.token,
            bitbucket_dc_base_url=access.instance_ref,
        )
    msg = f"Unsupported git provider for credentials: {provider}"
    raise ValueError(msg)


def to_review_runtime_config(
    integration: RepoIntegrationRow,
    access: GitAccessToken,
    *,
    llm_provider_id: str = "",
    llm_base_url: str = "",
    llm_api_token: str = "",
    llm_model: str = "",
    opencode_model: str = "",
) -> ReviewRuntimeConfig:
    credentials = access_token_to_credentials(access)
    gitlab_base_url = integration.gitlab_base_url.strip()
    if not gitlab_base_url:
        gitlab_base_url = credentials.gitlab_base_url
    bitbucket_dc_base_url = integration.bitbucket_dc_base_url.strip()
    if not bitbucket_dc_base_url:
        bitbucket_dc_base_url = credentials.bitbucket_dc_base_url
    ado_organization = integration.ado_organization.strip()
    if not ado_organization and access.git_provider == "azure-devops":
        ado_organization = access.instance_ref
    return ReviewRuntimeConfig(
        git_provider=integration.git_provider,
        github_webhook_secret=integration.github_webhook_secret,
        github_token=credentials.github_token,
        ado_organization=ado_organization,
        ado_project=integration.ado_project,
        ado_pat=credentials.ado_pat,
        ado_use_bearer=credentials.ado_use_bearer,
        ado_webhook_username=integration.ado_webhook_username,
        ado_webhook_password=integration.ado_webhook_password,
        gitlab_base_url=gitlab_base_url,
        gitlab_token=credentials.gitlab_token,
        gitlab_webhook_secret=integration.gitlab_webhook_secret,
        bitbucket_token=credentials.bitbucket_token,
        bitbucket_webhook_secret=integration.bitbucket_webhook_secret,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_token=credentials.bitbucket_dc_token,
        bitbucket_dc_webhook_username=integration.bitbucket_dc_webhook_username,
        bitbucket_dc_webhook_password=integration.bitbucket_dc_webhook_password,
        llm_provider_id=llm_provider_id,
        llm_base_url=llm_base_url,
        llm_api_token=llm_api_token,
        llm_model=llm_model,
        opencode_model=opencode_model,
    )


async def resolve_git_access_token(
    conn,
    integration: RepoIntegrationRow,
) -> GitAccessToken:
    if integration.credential_method == CredentialMethod.PAT:
        return map_pat_to_access_token(integration)
    if integration.connection_id is None:
        msg = "Git connection is required for connection-based repository integration"
        raise ValueError(msg)
    repo = GitProviderConnectionRepository(conn)
    connection = await repo.get_active(integration.connection_id)
    if connection is None:
        msg = "Git connection not found or revoked"
        raise ValueError(msg)
    if connection.team_id != integration.team_id:
        msg = "Git connection does not belong to this team"
        raise ValueError(msg)
    if connection.git_provider != integration.git_provider:
        msg = "Git connection provider does not match repository integration"
        raise ValueError(msg)
    return await map_connection_to_access_token(connection, conn=conn)


async def resolve_git_credentials(
    conn,
    integration: RepoIntegrationRow,
) -> ResolvedGitCredentials:
    access = await resolve_git_access_token(conn, integration)
    return access_token_to_credentials(access)


async def get_active_connection_for_team(
    conn,
    *,
    team_id: UUID,
    connection_id: UUID,
) -> GitProviderConnectionRow:
    repo = GitProviderConnectionRepository(conn)
    connection = await repo.get_active(connection_id)
    if connection is None:
        msg = "Git connection not found or revoked"
        raise ValueError(msg)
    if connection.team_id != team_id:
        msg = "Git connection does not belong to this team"
        raise ValueError(msg)
    return connection
