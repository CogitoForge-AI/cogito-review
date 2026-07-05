from __future__ import annotations

from uuid import UUID

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.schemas.git_connection import GitConnectionResponse
from app.services.git_connection_flows.finalize import GitConnectionRevokeOutcome


class NotImplementedOAuthFlow:
    async def redirect_uri(self, conn) -> str:
        del conn
        msg = "OAuth flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def build_authorize_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
        **params: str,
    ) -> str:
        del conn, team_id, user_id, params
        msg = "OAuth flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def complete_callback(
        self,
        conn,
        *,
        code: str,
        state: str,
    ) -> GitConnectionResponse:
        del conn, code, state
        msg = "OAuth flow is not implemented for this provider"
        raise NotImplementedError(msg)

    def clear_token_cache(self, connection_id: UUID) -> None:
        del connection_id
        msg = "OAuth flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def revoke_connection(
        self,
        _connection: GitProviderConnectionRow,
    ) -> GitConnectionRevokeOutcome:
        msg = "OAuth flow is not implemented for this provider"
        raise NotImplementedError(msg)


class NotImplementedGitAppFlow:
    async def is_configured(self, conn) -> bool:
        del conn
        return False

    async def build_install_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
    ) -> str:
        del conn, team_id, user_id
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def complete_install(
        self,
        conn,
        *,
        installation_id: int,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse:
        del conn, installation_id, team_id, connected_by_user_id
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def finish_install(
        self,
        conn,
        *,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse:
        del conn, team_id, connected_by_user_id
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def complete_install_from_webhook(
        self,
        conn,
        *,
        installation_id: int,
    ) -> GitConnectionResponse | None:
        del conn, installation_id
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def revoke_by_installation_id(self, conn, installation_id: int) -> None:
        del conn, installation_id
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)

    async def revoke_connection(
        self,
        _connection: GitProviderConnectionRow,
    ) -> GitConnectionRevokeOutcome:
        msg = "Git App flow is not implemented for this provider"
        raise NotImplementedError(msg)
