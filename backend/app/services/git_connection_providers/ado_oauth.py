from __future__ import annotations

import httpx
from coreview_shared.git.ado_oauth import (
    ADO_API_VERSION,
    ado_api_headers,
    normalize_ado_organization,
    validate_ado_organization,
)
from coreview_shared.git.azure_devops import parse_repo_full_name
from coreview_shared.git.models import GitConfigValidationResult
from coreview_shared.git.validation_helpers import result_from_http, validation_success

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.ado_oauth_tokens import get_ado_oauth_access_token
from app.services.git_connection_providers.ado_repos import list_ado_repos
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.public_urls import public_api_base_url


def ado_oauth_redirect_uri() -> str:
    return f"{public_api_base_url()}/api/v1/ado/oauth/callback"


class AdoOAuthGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        try:
            token = await get_ado_oauth_access_token(None, connection)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_credentials",
                message=str(exc),
                details={"provider": "azure-devops"},
            )

        organization = normalize_ado_organization(connection.instance_url)
        if not organization:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_organization",
                message="Azure DevOps organization is missing on this connection.",
                details={"provider": "azure-devops"},
            )

        try:
            await validate_ado_organization(organization, token)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="organization_access_failed",
                message=str(exc),
                details={"provider": "azure-devops", "organization": organization},
            )

        repo = repo_full_name.strip()
        if not repo:
            return validation_success("azure-devops")

        try:
            org, project, repo_name = parse_repo_full_name(
                repo,
                organization=organization,
            )
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="invalid_repo_full_name",
                message=str(exc),
                details={"provider": "azure-devops", "repo_full_name": repo},
            )

        if org.lower() != organization:
            return GitConfigValidationResult(
                ok=False,
                error_code="organization_mismatch",
                message=(
                    f"Repository organization '{org}' does not match connection "
                    f"organization '{organization}'."
                ),
                details={"provider": "azure-devops", "repo_full_name": repo},
            )

        headers = ado_api_headers(token)
        url = (
            f"https://dev.azure.com/{organization}/{project}/_apis/git/repositories/"
            f"{repo_name}?api-version={ADO_API_VERSION}"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            repo_response = await client.get(url, headers=headers)
            if repo_response.status_code >= 400:
                return result_from_http(
                    repo_response.status_code,
                    git_provider="azure-devops",
                    repo_full_name=repo,
                    context="repository access",
                )
        return validation_success("azure-devops")

    async def list_repositories(
        self,
        connection: GitProviderConnectionRow,
        *,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        conn=None,
    ) -> tuple[list[RemoteRepository], int]:
        try:
            token = await get_ado_oauth_access_token(conn, connection)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        organization = normalize_ado_organization(connection.instance_url)
        if not organization:
            return [], 0
        return await list_ado_repos(
            token,
            organization=organization,
            query=search.strip().lower(),
            limit=limit,
            offset=offset,
            use_bearer=True,
        )
