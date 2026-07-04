from __future__ import annotations

import httpx
from coreview_shared.git.models import GitConfigValidationResult

from app.providers.factory import build_git_provider
from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.base import (
    GitConnectionProvider,
    RemoteRepository,
)
from app.services.git_credentials import connection_to_runtime_config


class PatGitConnectionProvider(GitConnectionProvider):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult:
        runtime = connection_to_runtime_config(connection)
        git = build_git_provider(runtime)
        return await git.validate_git_config(repo_full_name.strip())

    async def list_repositories(
        self,
        connection: GitProviderConnectionRow,
        *,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[RemoteRepository], int]:
        secrets = connection.decrypted_secrets()
        token = secrets.get("token", "")
        if not token:
            return [], 0

        query = search.strip().lower()
        if connection.git_provider == "gitlab":
            return await _list_gitlab_repos(
                token,
                base_url=connection.instance_url,
                query=query,
                limit=limit,
                offset=offset,
            )
        if connection.git_provider == "azure-devops":
            return await _list_ado_repos(token, query=query, limit=limit, offset=offset)
        if connection.git_provider == "github":
            return await _list_github_repos(
                token,
                query=query,
                limit=limit,
                offset=offset,
            )
        return [], 0


async def _list_github_repos(
    token: str,
    *,
    query: str,
    limit: int,
    offset: int,
) -> tuple[list[RemoteRepository], int]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    per_page = min(max(limit, 1), 100)
    page = offset // per_page + 1 if per_page else 1
    params = {
        "affiliation": "owner,collaborator,organization_member",
        "sort": "updated",
        "direction": "desc",
        "per_page": per_page,
        "page": page,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            "https://api.github.com/user/repos",
            headers=headers,
            params=params,
        )
        if response.status_code >= 400:
            return [], 0
        data = response.json()
        if not isinstance(data, list):
            return [], 0
        items = [
            RemoteRepository(
                id=str(repo.get("id", "")),
                full_name=str(repo.get("full_name", "")),
                name=str(repo.get("name", "")),
                url=repo.get("html_url"),
            )
            for repo in data
            if isinstance(repo, dict) and repo.get("full_name")
        ]
        if query:
            items = [repo for repo in items if query in repo.full_name.lower()]
        return items[:limit], len(items)


async def _list_gitlab_repos(
    token: str,
    *,
    base_url: str,
    query: str,
    limit: int,
    offset: int,
) -> tuple[list[RemoteRepository], int]:
    api_base = (base_url.strip() or "https://gitlab.com").rstrip("/") + "/api/v4"
    headers = {"PRIVATE-TOKEN": token}
    page = offset // limit + 1 if limit else 1
    params: dict[str, str | int] = {
        "membership": "true",
        "simple": "true",
        "order_by": "updated_at",
        "sort": "desc",
        "per_page": min(limit, 100),
        "page": page,
    }
    if query:
        params["search"] = query
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{api_base}/projects",
            headers=headers,
            params=params,
        )
        if response.status_code >= 400:
            return [], 0
        data = response.json()
        if not isinstance(data, list):
            return [], 0
        items = [
            RemoteRepository(
                id=str(project.get("id", "")),
                full_name=str(project.get("path_with_namespace", "")),
                name=str(project.get("name", "")),
                url=project.get("web_url"),
            )
            for project in data
            if isinstance(project, dict) and project.get("path_with_namespace")
        ]
        return items[:limit], len(items)


async def _list_ado_repos(
    token: str,
    *,
    query: str,
    limit: int,
    offset: int,
) -> tuple[list[RemoteRepository], int]:
    import base64

    auth = base64.b64encode(f":{token}".encode()).decode()
    headers = {"Accept": "application/json", "Authorization": f"Basic {auth}"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        profile = await client.get(
            "https://dev.azure.com/_apis/profile/profiles/me?api-version=7.1",
            headers=headers,
        )
        if profile.status_code >= 400:
            return [], 0
        profile_data = profile.json()
        if not isinstance(profile_data, dict):
            return [], 0
        org_id = profile_data.get("id")
        if not org_id:
            return [], 0
        accounts = await client.get(
            f"https://app.vssps.visualstudio.com/_apis/accounts?memberId={org_id}&api-version=7.1",
            headers=headers,
        )
        if accounts.status_code >= 400:
            return [], 0
        account_data = accounts.json()
        values = account_data.get("value") if isinstance(account_data, dict) else None
        if not isinstance(values, list) or not values:
            return [], 0
        organization = values[0].get("accountName")
        if not isinstance(organization, str) or not organization:
            return [], 0
        projects = await client.get(
            f"https://dev.azure.com/{organization}/_apis/projects?api-version=7.1",
            headers=headers,
        )
        if projects.status_code >= 400:
            return [], 0
        project_data = projects.json()
        project_values = (
            project_data.get("value") if isinstance(project_data, dict) else None
        )
        if not isinstance(project_values, list):
            return [], 0
        items: list[RemoteRepository] = []
        for project in project_values:
            if not isinstance(project, dict):
                continue
            project_name = project.get("name")
            if not isinstance(project_name, str) or not project_name:
                continue
            repos = await client.get(
                f"https://dev.azure.com/{organization}/{project_name}/_apis/git/repositories?api-version=7.1",
                headers=headers,
            )
            if repos.status_code >= 400:
                continue
            repo_data = repos.json()
            repo_values = (
                repo_data.get("value") if isinstance(repo_data, dict) else None
            )
            if not isinstance(repo_values, list):
                continue
            for repo in repo_values:
                if not isinstance(repo, dict):
                    continue
                repo_name = repo.get("name")
                repo_id = repo.get("id")
                if not isinstance(repo_name, str) or not repo_name:
                    continue
                full_name = f"{organization}/{project_name}/{repo_name}"
                if query and query not in full_name.lower():
                    continue
                items.append(
                    RemoteRepository(
                        id=str(repo_id or full_name),
                        full_name=full_name,
                        name=repo_name,
                        url=repo.get("webUrl"),
                    )
                )
        total = len(items)
        return items[offset : offset + limit], total
