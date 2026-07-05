from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)


@dataclass(frozen=True, slots=True)
class GitConnectionRevokeOutcome:
    warnings: tuple[str, ...] = ()


class GitConnectionRevokeBlockedError(ValueError):
    """Raised when active linked repos block user-initiated revoke."""


async def wipe_connection_secrets(conn, connection_id: UUID) -> None:
    await GitProviderConnectionRepository(conn).update_secrets(connection_id, {})


async def disable_linked_integrations(conn, connection_id: UUID) -> None:
    await conn.execute(
        """
        UPDATE repo_integrations
        SET enabled = false, updated_at = now()
        WHERE connection_id = $1
        """,
        connection_id,
    )


async def finalize_connection_revoke(
    conn,
    connection_id: UUID,
) -> GitProviderConnectionRow:
    await wipe_connection_secrets(conn, connection_id)
    row = await GitProviderConnectionRepository(conn).revoke(connection_id)
    if row is None or row.revoked_at is None:
        msg = "git connection not found"
        raise ValueError(msg)
    return row
