from __future__ import annotations

import httpx
from coreview_shared.git.gitlab_oauth import gitlab_api_headers

from app.services.git_connection_providers.base import RemoteRepository


async def list_gitlab_repos(
    token: str,
    *,
    base_url: str,
    query: str,
    limit: int,
    offset: int,
    use_bearer: bool = False,
) -> tuple[list[RemoteRepository], int]:
    del use_bearer
    api_base = (base_url.strip() or "https://gitlab.com").rstrip("/") + "/api/v4"
    headers = gitlab_api_headers(token)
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
        if response.status_code == 401:
            msg = (
                "GitLab OAuth token is invalid or expired. "
                "Reconnect GitLab under Team → Git Connections."
            )
            raise ValueError(msg)
        if response.status_code == 403:
            msg = (
                "Insufficient GitLab permissions to list repositories "
                "for this connection."
            )
            raise ValueError(msg)
        if response.status_code >= 400:
            msg = (
                f"GitLab API returned HTTP {response.status_code} "
                "while listing repositories."
            )
            raise ValueError(msg)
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
