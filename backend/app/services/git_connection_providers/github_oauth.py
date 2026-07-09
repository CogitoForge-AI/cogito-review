from __future__ import annotations

import httpx
from coreview_shared.git.github_oauth import GITHUB_API_BASE, github_api_headers
from coreview_shared.git.models import GitConfigValidationResult
from coreview_shared.git.validation_helpers import result_from_http, validation_success

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.github_oauth_tokens import get_github_oauth_access_token


class GithubOAuthGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        try:
            token = await get_github_oauth_access_token(None, connection)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_credentials",
                message=str(exc),
                details={"provider": "github"},
            )

        headers = github_api_headers(token)
        async with httpx.AsyncClient(timeout=15.0) as client:
            user_response = await client.get(f"{GITHUB_API_BASE}/user", headers=headers)
            if user_response.status_code >= 400:
                return result_from_http(
                    user_response.status_code,
                    git_provider="github",
                    context="authentication",
                )

            repo = repo_full_name.strip()
            if not repo:
                return validation_success("github")

            repo_response = await client.get(
                f"{GITHUB_API_BASE}/repos/{repo}",
                headers=headers,
            )
            if repo_response.status_code >= 400:
                return result_from_http(
                    repo_response.status_code,
                    git_provider="github",
                    repo_full_name=repo,
                    context="repository access",
                )
        return validation_success("github")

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
            token = await get_github_oauth_access_token(conn, connection)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

        query = search.strip().lower()
        per_page = min(max(limit, 1), 100)
        page = offset // per_page + 1 if per_page else 1
        headers = github_api_headers(token)
        params = {
            "affiliation": "owner,collaborator,organization_member",
            "sort": "updated",
            "direction": "desc",
            "per_page": str(per_page),
            "page": str(page),
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{GITHUB_API_BASE}/user/repos",
                headers=headers,
                params=params,
            )
            if response.status_code >= 400:
                return [], 0
            data = response.json()
        if not isinstance(data, list):
            return [], 0

        repositories = [
            RemoteRepository(
                id=str(item.get("id", "")),
                full_name=str(item.get("full_name", "")),
                name=str(item.get("name", "")),
                url=(
                    item.get("html_url")
                    if isinstance(item.get("html_url"), str)
                    else None
                ),
            )
            for item in data
            if isinstance(item, dict) and item.get("full_name")
        ]
        if query:
            repositories = [
                repo for repo in repositories if query in repo.full_name.lower()
            ]
        total = len(repositories)
        return repositories[:limit], total
