from __future__ import annotations

import httpx
from coreview_shared.git.github_app import (
    get_installation,
    list_installation_repositories,
)
from coreview_shared.git.models import GitConfigValidationResult
from coreview_shared.git.validation_helpers import result_from_http, validation_success

from app.database import run_with_connection
from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.github_app_tokens import get_cached_installation_token
from app.services.system_settings import (
    github_app_configured,
    load_github_app_credentials,
)


class GithubAppGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        configured = await run_with_connection(github_app_configured)
        if not configured:
            return GitConfigValidationResult(
                ok=False,
                error_code="not_configured",
                message="GitHub App is not configured on the server.",
                details={"provider": "github"},
            )
        if connection.installation_id is None:
            return GitConfigValidationResult(
                ok=False,
                error_code="missing_installation",
                message="GitHub App connection is missing installation_id.",
                details={"provider": "github"},
            )

        credentials = await run_with_connection(load_github_app_credentials)
        try:
            await get_installation(
                credentials.github_app_id.strip(),
                credentials.github_app_private_key.strip(),
                connection.installation_id,
            )
        except httpx.HTTPStatusError as exc:
            return result_from_http(
                exc.response.status_code,
                git_provider="github",
                context="GitHub App installation",
            )
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="invalid_installation",
                message=str(exc),
                details={"provider": "github"},
            )

        repo = repo_full_name.strip()
        if not repo:
            return validation_success("github")

        try:
            token = await get_cached_installation_token(connection.installation_id)
        except ValueError as exc:
            return GitConfigValidationResult(
                ok=False,
                error_code="token_mint_failed",
                message=str(exc),
                details={"provider": "github"},
            )

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            repo_response = await client.get(
                f"https://api.github.com/repos/{repo}",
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
        if connection.installation_id is None:
            return [], 0
        try:
            token = await get_cached_installation_token(connection.installation_id)
        except ValueError:
            return [], 0

        query = search.strip().lower()
        per_page = min(max(limit, 1), 100)
        page = offset // per_page + 1 if per_page else 1
        items, total = await list_installation_repositories(
            token,
            page=page,
            per_page=per_page,
        )
        repositories = [
            RemoteRepository(
                id=str(repo.id),
                full_name=repo.full_name,
                name=repo.name,
                url=repo.html_url,
            )
            for repo in items
        ]
        if query:
            repositories = [
                repo for repo in repositories if query in repo.full_name.lower()
            ]
            total = len(repositories)
        return repositories[:limit], total
