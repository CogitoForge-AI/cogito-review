from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.config import ReviewRuntimeConfig
from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.repo_integrations import RepoIntegrationRow
from app.services.github_app_tokens import get_cached_installation_token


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


def _token_from_connection(connection: GitProviderConnectionRow) -> str:
    return connection.decrypted_secrets().get("token", "")


def map_connection_to_credentials(
    connection: GitProviderConnectionRow,
) -> ResolvedGitCredentials:
    token = _token_from_connection(connection)
    provider = connection.git_provider
    instance_url = connection.instance_url.strip()
    if provider == "github":
        return ResolvedGitCredentials(github_token=token)
    if provider == "gitlab":
        return ResolvedGitCredentials(
            gitlab_token=token,
            gitlab_base_url=instance_url,
        )
    if provider == "azure-devops":
        return ResolvedGitCredentials(ado_pat=token)
    if provider == "bitbucket":
        return ResolvedGitCredentials(bitbucket_token=token)
    if provider == "bitbucket-dc":
        return ResolvedGitCredentials(
            bitbucket_dc_token=token,
            bitbucket_dc_base_url=instance_url,
        )
    msg = f"Unsupported git provider for credentials: {provider}"
    raise ValueError(msg)


async def map_connection_to_credentials_async(
    connection: GitProviderConnectionRow,
    *,
    conn=None,
) -> ResolvedGitCredentials:
    if connection.git_provider == "github" and connection.auth_type == "app":
        token = await get_cached_installation_token(connection.installation_id)
        return ResolvedGitCredentials(github_token=token)
    if connection.git_provider == "gitlab" and connection.auth_type == "oauth":
        from app.services.gitlab_oauth_tokens import get_gitlab_oauth_access_token

        token = await get_gitlab_oauth_access_token(conn, connection)
        return ResolvedGitCredentials(
            gitlab_token=token,
            gitlab_base_url=connection.instance_url,
        )
    if connection.git_provider == "azure-devops" and connection.auth_type == "oauth":
        from app.services.ado_oauth_tokens import get_ado_oauth_access_token

        token = await get_ado_oauth_access_token(conn, connection)
        return ResolvedGitCredentials(ado_pat=token, ado_use_bearer=True)
    if connection.git_provider == "bitbucket" and connection.auth_type == "oauth":
        from app.services.bitbucket_oauth_tokens import get_bitbucket_oauth_access_token

        token = await get_bitbucket_oauth_access_token(conn, connection)
        return ResolvedGitCredentials(bitbucket_token=token)
    return map_connection_to_credentials(connection)


def connection_to_runtime_config(
    connection: GitProviderConnectionRow,
) -> ReviewRuntimeConfig:
    credentials = map_connection_to_credentials(connection)
    return ReviewRuntimeConfig(
        git_provider=connection.git_provider,
        github_webhook_secret="",
        github_token=credentials.github_token,
        ado_pat=credentials.ado_pat,
        gitlab_base_url=credentials.gitlab_base_url,
        gitlab_token=credentials.gitlab_token,
        bitbucket_token=credentials.bitbucket_token,
        bitbucket_dc_base_url=credentials.bitbucket_dc_base_url,
        bitbucket_dc_token=credentials.bitbucket_dc_token,
        llm_provider_id="",
        llm_base_url="",
        llm_api_token="",
        llm_model="",
    )


async def resolve_git_credentials(
    conn,
    integration: RepoIntegrationRow,
) -> ResolvedGitCredentials:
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
    return await map_connection_to_credentials_async(connection, conn=conn)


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
