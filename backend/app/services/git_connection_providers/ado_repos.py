from __future__ import annotations

import httpx
from coreview_shared.git.ado_oauth import ADO_API_VERSION, ado_api_headers

from app.services.git_connection_providers.base import RemoteRepository


async def list_ado_repos(
    token: str,
    *,
    organization: str,
    query: str,
    limit: int,
    offset: int,
    use_bearer: bool = False,
) -> tuple[list[RemoteRepository], int]:
    org = organization.strip()
    if not org:
        return [], 0
    headers = ado_api_headers(token, use_bearer=use_bearer)
    async with httpx.AsyncClient(timeout=20.0) as client:
        projects = await client.get(
            f"https://dev.azure.com/{org}/_apis/projects?api-version={ADO_API_VERSION}",
            headers=headers,
        )
        if projects.status_code == 401:
            msg = (
                "Azure DevOps OAuth token is invalid or expired. "
                "Reconnect Azure DevOps under Team → Git Connections."
            )
            raise ValueError(msg)
        if projects.status_code == 403:
            msg = (
                "Insufficient Azure DevOps permissions to list repositories "
                "for this organization."
            )
            raise ValueError(msg)
        if projects.status_code >= 400:
            msg = (
                f"Azure DevOps API returned HTTP {projects.status_code} "
                "while listing projects."
            )
            raise ValueError(msg)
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
                f"https://dev.azure.com/{org}/{project_name}/_apis/git/repositories"
                f"?api-version={ADO_API_VERSION}",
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
                full_name = f"{org}/{project_name}/{repo_name}"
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
