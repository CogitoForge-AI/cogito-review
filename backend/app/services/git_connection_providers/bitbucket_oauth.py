from __future__ import annotations

import httpx
from coreview_shared.git.bitbucket_cloud import parse_repo_full_name
from coreview_shared.git.bitbucket_oauth import (
    BITBUCKET_API_BASE,
    bitbucket_api_headers,
    validate_bitbucket_workspace_access,
)
from coreview_shared.git.models import GitConfigValidationResult
from coreview_shared.git.validation_helpers import result_from_http, validation_success

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.bitbucket_oauth_tokens import get_bitbucket_oauth_access_token
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.git_connection_providers.bitbucket_repos import list_bitbucket_repos
from app.services.public_urls import public_api_base_url


def bitbucket_oauth_redirect_uri() -> str:
    return f"{public_api_base_url()}/api/v1/bitbucket/oauth/callback"


class BitbucketOAuthGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        workspace = connection.instance_url.strip()
        if not workspace:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_workspace",
                message="Bitbucket workspace slug is missing on this connection.",
                details={"provider": "bitbucket"},
            )

        try:
            token = await get_bitbucket_oauth_access_token(None, connection)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_credentials",
                message=str(exc),
                details={"provider": "bitbucket"},
            )

        try:
            await validate_bitbucket_workspace_access(token, workspace)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="workspace_access_failed",
                message=str(exc),
                details={"provider": "bitbucket", "workspace": workspace},
            )

        repo = repo_full_name.strip()
        if not repo:
            return validation_success("bitbucket")

        try:
            parsed_workspace, repo_slug = parse_repo_full_name(repo)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="invalid_repo_full_name",
                message=str(exc),
                details={"provider": "bitbucket", "repo_full_name": repo},
            )

        if parsed_workspace.lower() != workspace.lower():
            return GitConfigValidationResult(
                ok=False,
                error_code="workspace_mismatch",
                message=(
                    f"Repository workspace '{parsed_workspace}' does not match "
                    f"connection workspace '{workspace}'."
                ),
                details={"provider": "bitbucket", "repo_full_name": repo},
            )

        headers = bitbucket_api_headers(token)
        async with httpx.AsyncClient(timeout=15.0) as client:
            repo_response = await client.get(
                f"{BITBUCKET_API_BASE}/repositories/{parsed_workspace}/{repo_slug}",
                headers=headers,
            )
            if repo_response.status_code >= 400:
                return result_from_http(
                    repo_response.status_code,
                    git_provider="bitbucket",
                    repo_full_name=repo,
                    context="repository access",
                )
        return validation_success("bitbucket")

    async def list_repositories(
        self,
        connection: GitProviderConnectionRow,
        *,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        conn=None,
    ) -> tuple[list[RemoteRepository], int]:
        workspace = connection.instance_url.strip()
        if not workspace:
            return [], 0
        try:
            token = await get_bitbucket_oauth_access_token(conn, connection)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return await list_bitbucket_repos(
            token,
            workspace=workspace,
            query=search.strip().lower(),
            limit=limit,
            offset=offset,
        )
