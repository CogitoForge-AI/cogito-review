from __future__ import annotations

import httpx
from coreview_shared.git.gitlab import parse_repo_full_name
from coreview_shared.git.gitlab_oauth import gitlab_api_headers, resolve_gitlab_api_base
from coreview_shared.git.models import GitConfigValidationResult
from coreview_shared.git.validation_helpers import result_from_http, validation_success

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.git_connection_providers.gitlab_repos import list_gitlab_repos
from app.services.gitlab_oauth_tokens import get_gitlab_oauth_access_token


class GitLabOAuthGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        try:
            token = await get_gitlab_oauth_access_token(None, connection)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_credentials",
                message=str(exc),
                details={"provider": "gitlab"},
            )

        api_base = resolve_gitlab_api_base(connection.instance_url)
        headers = gitlab_api_headers(token)
        async with httpx.AsyncClient(timeout=15.0) as client:
            user_response = await client.get(f"{api_base}/user", headers=headers)
            if user_response.status_code >= 400:
                return result_from_http(
                    user_response.status_code,
                    git_provider="gitlab",
                    context="authentication",
                )

            repo = repo_full_name.strip()
            if not repo:
                return validation_success("gitlab")

            project = parse_repo_full_name(repo)
            from urllib.parse import quote

            encoded = quote(project, safe="")
            project_response = await client.get(
                f"{api_base}/projects/{encoded}",
                headers=headers,
            )
            if project_response.status_code >= 400:
                return result_from_http(
                    project_response.status_code,
                    git_provider="gitlab",
                    repo_full_name=repo,
                    context="project access",
                )
        return validation_success("gitlab")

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
            token = await get_gitlab_oauth_access_token(conn, connection)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return await list_gitlab_repos(
            token,
            base_url=connection.instance_url,
            query=search.strip().lower(),
            limit=limit,
            offset=offset,
            use_bearer=True,
        )


def gitlab_oauth_redirect_uri() -> str:
    from app.services.public_urls import public_api_base_url

    return f"{public_api_base_url()}/api/v1/gitlab/oauth/callback"
