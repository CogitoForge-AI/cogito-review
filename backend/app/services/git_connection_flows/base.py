from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.schemas.git_connection import GitConnectionResponse
from app.services.git_connection_flows.finalize import GitConnectionRevokeOutcome


class OAuthConnectionFlow(Protocol):
    async def redirect_uri(self, conn) -> str: ...

    async def build_authorize_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
        **params: str,
    ) -> str: ...

    async def complete_callback(
        self,
        conn,
        *,
        code: str,
        state: str,
    ) -> GitConnectionResponse: ...

    def clear_token_cache(self, connection_id: UUID) -> None: ...

    async def revoke_connection(
        self,
        connection: GitProviderConnectionRow,
    ) -> GitConnectionRevokeOutcome: ...


class GitAppConnectionFlow(Protocol):
    async def is_configured(self, conn) -> bool: ...

    async def build_install_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
    ) -> str: ...

    async def complete_install(
        self,
        conn,
        *,
        installation_id: int,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse: ...

    async def finish_install(
        self,
        conn,
        *,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse: ...

    async def complete_install_from_webhook(
        self,
        conn,
        *,
        installation_id: int,
    ) -> GitConnectionResponse | None: ...

    async def revoke_by_installation_id(self, conn, installation_id: int) -> None: ...

    async def revoke_connection(
        self,
        connection: GitProviderConnectionRow,
    ) -> GitConnectionRevokeOutcome: ...
