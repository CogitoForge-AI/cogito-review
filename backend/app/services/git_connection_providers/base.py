from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from coreview_shared.git.models import GitConfigValidationResult

from app.repositories.git_provider_connections import GitProviderConnectionRow


@dataclass(frozen=True, slots=True)
class RemoteRepository:
    id: str
    full_name: str
    name: str
    url: str | None = None


class GitConnectionProvider(Protocol):
    async def validate_connection(
        self,
        connection: GitProviderConnectionRow,
        *,
        repo_full_name: str = "",
    ) -> GitConfigValidationResult: ...

    async def list_repositories(
        self,
        connection: GitProviderConnectionRow,
        *,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        conn=None,
    ) -> tuple[list[RemoteRepository], int]: ...
