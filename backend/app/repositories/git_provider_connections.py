import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from app.services.secrets import decrypt_secrets_dict, encrypt_secrets_dict

_SELECT_COLUMNS = """
    id, team_id, git_provider, instance_url, auth_type,
    external_account_id, installation_id, encrypted_secrets,
    connected_by_user_id, connected_at, revoked_at,
    created_at, updated_at
"""


@dataclass(frozen=True, slots=True)
class GitProviderConnectionRow:
    id: UUID
    team_id: UUID
    git_provider: str
    instance_url: str
    auth_type: str
    external_account_id: str
    installation_id: int | None
    encrypted_secrets: dict[str, str]
    connected_by_user_id: UUID | None
    connected_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def decrypted_secrets(self) -> dict[str, str]:
        return decrypt_secrets_dict(self.encrypted_secrets)


class GitProviderConnectionRepository:
    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def list_for_team(
        self,
        team_id: UUID,
        *,
        include_revoked: bool = False,
    ) -> list[GitProviderConnectionRow]:
        clauses = ["team_id = $1"]
        args: list[object] = [team_id]
        if not include_revoked:
            clauses.append("revoked_at IS NULL")
        query = f"""
            SELECT {_SELECT_COLUMNS}
            FROM git_provider_connections
            WHERE {" AND ".join(clauses)}
            ORDER BY git_provider ASC, instance_url ASC, connected_at DESC
        """
        rows = await self._conn.fetch(query, *args)
        return [_row_to_connection(row) for row in rows]

    async def get(self, connection_id: UUID) -> GitProviderConnectionRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM git_provider_connections
            WHERE id = $1
            """,
            connection_id,
        )
        return _row_to_connection(row) if row else None

    async def get_active(self, connection_id: UUID) -> GitProviderConnectionRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM git_provider_connections
            WHERE id = $1 AND revoked_at IS NULL
            """,
            connection_id,
        )
        return _row_to_connection(row) if row else None

    async def get_active_for_team_provider(
        self,
        *,
        team_id: UUID,
        git_provider: str,
        instance_url: str,
        auth_type: str | None = None,
    ) -> GitProviderConnectionRow | None:
        clauses = [
            "team_id = $1",
            "git_provider = $2",
            "instance_url = $3",
            "revoked_at IS NULL",
        ]
        args: list[object] = [team_id, git_provider, instance_url.strip()]
        if auth_type is not None:
            clauses.append(f"auth_type = ${len(args) + 1}")
            args.append(auth_type)
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM git_provider_connections
            WHERE {" AND ".join(clauses)}
            ORDER BY connected_at DESC
            LIMIT 1
            """,
            *args,
        )
        return _row_to_connection(row) if row else None

    async def count_linked_repos(self, connection_id: UUID) -> int:
        return (
            await self._conn.fetchval(
                """
                SELECT COUNT(*)::int
                FROM repo_integrations
                WHERE connection_id = $1
                """,
                connection_id,
            )
            or 0
        )

    async def count_active_linked_repos(self, connection_id: UUID) -> int:
        return (
            await self._conn.fetchval(
                """
                SELECT COUNT(*)::int
                FROM repo_integrations
                WHERE connection_id = $1 AND enabled = true
                """,
                connection_id,
            )
            or 0
        )

    async def create(
        self,
        *,
        team_id: UUID,
        git_provider: str,
        instance_url: str,
        auth_type: str,
        secrets: dict[str, str],
        external_account_id: str = "",
        installation_id: int | None = None,
        connected_by_user_id: UUID | None = None,
    ) -> GitProviderConnectionRow:
        row = await self._conn.fetchrow(
            f"""
            INSERT INTO git_provider_connections (
                team_id, git_provider, instance_url, auth_type,
                external_account_id, installation_id, encrypted_secrets,
                connected_by_user_id
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8)
            RETURNING {_SELECT_COLUMNS}
            """,
            team_id,
            git_provider,
            instance_url.strip(),
            auth_type,
            external_account_id,
            installation_id,
            json.dumps(encrypt_secrets_dict(secrets)),
            connected_by_user_id,
        )
        if row is None:
            msg = "failed to create git provider connection"
            raise RuntimeError(msg)
        return _row_to_connection(row)

    async def get_active_by_installation_id(
        self,
        installation_id: int,
    ) -> GitProviderConnectionRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM git_provider_connections
            WHERE installation_id = $1
              AND git_provider = 'github'
              AND revoked_at IS NULL
            """,
            installation_id,
        )
        return _row_to_connection(row) if row else None

    async def list_active_github_installation_ids(self) -> set[int]:
        rows = await self._conn.fetch(
            """
            SELECT installation_id
            FROM git_provider_connections
            WHERE git_provider = 'github'
              AND auth_type = 'app'
              AND revoked_at IS NULL
              AND installation_id IS NOT NULL
            """,
        )
        return {
            int(row["installation_id"])
            for row in rows
            if row["installation_id"] is not None
        }

    async def revoke_active_for_team_provider(
        self,
        *,
        team_id: UUID,
        git_provider: str,
        instance_url: str = "",
        auth_type: str | None = None,
    ) -> None:
        clauses = [
            "team_id = $1",
            "git_provider = $2",
            "instance_url = $3",
            "revoked_at IS NULL",
        ]
        args: list[object] = [team_id, git_provider, instance_url]
        if auth_type is not None:
            clauses.append(f"auth_type = ${len(args) + 1}")
            args.append(auth_type)
        await self._conn.execute(
            f"""
            UPDATE git_provider_connections
            SET revoked_at = now(), updated_at = now()
            WHERE {" AND ".join(clauses)}
            """,
            *args,
        )

    async def revoke(self, connection_id: UUID) -> GitProviderConnectionRow | None:
        row = await self._conn.fetchrow(
            f"""
            UPDATE git_provider_connections
            SET revoked_at = now(), updated_at = now()
            WHERE id = $1 AND revoked_at IS NULL
            RETURNING {_SELECT_COLUMNS}
            """,
            connection_id,
        )
        return _row_to_connection(row) if row else None

    async def update_secrets(
        self,
        connection_id: UUID,
        secrets: dict[str, str],
    ) -> GitProviderConnectionRow | None:
        row = await self._conn.fetchrow(
            f"""
            UPDATE git_provider_connections
            SET encrypted_secrets = $2::jsonb, updated_at = now()
            WHERE id = $1 AND revoked_at IS NULL
            RETURNING {_SELECT_COLUMNS}
            """,
            connection_id,
            json.dumps(encrypt_secrets_dict(secrets)),
        )
        return _row_to_connection(row) if row else None


def _parse_encrypted_secrets(raw: object) -> dict[str, str]:
    if isinstance(raw, dict):
        secrets = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        secrets = parsed if isinstance(parsed, dict) else {}
    else:
        secrets = {}
    return {str(key): str(value) for key, value in secrets.items()}


def _row_to_connection(row: asyncpg.Record) -> GitProviderConnectionRow:
    secrets = _parse_encrypted_secrets(row["encrypted_secrets"])
    return GitProviderConnectionRow(
        id=row["id"],
        team_id=row["team_id"],
        git_provider=row["git_provider"],
        instance_url=row["instance_url"],
        auth_type=row["auth_type"],
        external_account_id=row["external_account_id"],
        installation_id=row["installation_id"],
        encrypted_secrets=secrets,
        connected_by_user_id=row["connected_by_user_id"],
        connected_at=row["connected_at"],
        revoked_at=row["revoked_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
