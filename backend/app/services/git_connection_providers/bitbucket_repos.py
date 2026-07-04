from __future__ import annotations

import httpx
from coreview_shared.git.bitbucket_cloud import parse_repo_full_name
from coreview_shared.git.bitbucket_oauth import (
    BITBUCKET_API_BASE,
    bitbucket_api_headers,
)

from app.services.git_connection_providers.base import RemoteRepository


async def list_bitbucket_repos(
    token: str,
    *,
    workspace: str,
    query: str,
    limit: int,
    offset: int,
) -> tuple[list[RemoteRepository], int]:
    normalized_workspace = workspace.strip().lower()
    if not normalized_workspace:
        return [], 0

    headers = bitbucket_api_headers(token)
    page_len = min(max(limit, 1), 100)
    page = offset // page_len + 1 if page_len else 1
    params: dict[str, str | int] = {
        "pagelen": page_len,
        "page": page,
        "sort": "-updated_on",
    }
    if query:
        params["q"] = f'name~"{query}" OR slug~"{query}"'

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{BITBUCKET_API_BASE}/repositories/{normalized_workspace}",
            headers=headers,
            params=params,
        )
        if response.status_code == 401:
            msg = (
                "Bitbucket OAuth token is invalid or expired. "
                "Reconnect Bitbucket under Team → Git Connections."
            )
            raise ValueError(msg)
        if response.status_code == 403:
            msg = (
                "Insufficient Bitbucket permissions to list repositories "
                "for this workspace."
            )
            raise ValueError(msg)
        if response.status_code >= 400:
            msg = (
                f"Bitbucket API returned HTTP {response.status_code} "
                "while listing repositories."
            )
            raise ValueError(msg)
        data = response.json()
        if not isinstance(data, dict):
            return [], 0
        values = data.get("values")
        if not isinstance(values, list):
            return [], 0

        items: list[RemoteRepository] = []
        for repo in values:
            if not isinstance(repo, dict):
                continue
            slug = repo.get("slug")
            full_name = repo.get("full_name")
            name = repo.get("name")
            repo_uuid = repo.get("uuid")
            if not isinstance(slug, str) or not slug:
                continue
            resolved_full_name = (
                str(full_name)
                if isinstance(full_name, str) and full_name
                else f"{normalized_workspace}/{slug}"
            )
            if query and query not in resolved_full_name.lower():
                continue
            links = repo.get("links")
            html_url = None
            if isinstance(links, dict):
                html = links.get("html")
                if isinstance(html, dict):
                    href = html.get("href")
                    if isinstance(href, str):
                        html_url = href
            items.append(
                RemoteRepository(
                    id=str(repo_uuid or resolved_full_name),
                    full_name=resolved_full_name,
                    name=str(name) if isinstance(name, str) else slug,
                    url=html_url,
                )
            )
        return items[:limit], len(items)


def parse_bitbucket_repo_full_name(repo_full_name: str, *, workspace: str) -> str:
    repo = repo_full_name.strip()
    if not repo:
        return repo
    try:
        parsed_workspace, _ = parse_repo_full_name(repo)
    except ValueError:
        return repo
    if parsed_workspace.lower() != workspace.strip().lower():
        msg = (
            f"Repository workspace '{parsed_workspace}' does not match connection "
            f"workspace '{workspace}'."
        )
        raise ValueError(msg)
    return repo
