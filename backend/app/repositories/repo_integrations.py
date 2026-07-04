import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from app.services.secrets import decrypt_secrets_dict, encrypt_secrets_dict

_ADO_COLUMNS = """
    ado_organization, ado_project,
    ado_webhook_username, ado_webhook_password,
    ado_service_hook_ids
"""

_GITLAB_COLUMNS = """
    gitlab_base_url, gitlab_webhook_secret
"""

_BITBUCKET_COLUMNS = """
    bitbucket_webhook_secret,
    bitbucket_dc_base_url,
    bitbucket_dc_webhook_username, bitbucket_dc_webhook_password
"""

_SELECT_COLUMNS = f"""
    id, team_id, connection_id, credential_method, encrypted_token,
    external_repo_id, name, git_provider, repo_full_name,
    llm_provider_id, github_webhook_secret, system_prompt, enabled,
    {_ADO_COLUMNS},
    {_GITLAB_COLUMNS},
    {_BITBUCKET_COLUMNS},
    created_at, updated_at
"""


@dataclass(frozen=True, slots=True)
class RepoIntegrationRow:
    id: UUID
    team_id: UUID
    connection_id: UUID | None
    credential_method: str
    encrypted_token: dict[str, str]
    external_repo_id: str
    name: str
    git_provider: str
    repo_full_name: str
    llm_provider_id: UUID | None
    github_webhook_secret: str
    system_prompt: str
    enabled: bool
    ado_organization: str
    ado_project: str
    ado_webhook_username: str
    ado_webhook_password: str
    ado_service_hook_ids: list[str]
    gitlab_base_url: str
    gitlab_webhook_secret: str
    bitbucket_webhook_secret: str
    bitbucket_dc_base_url: str
    bitbucket_dc_webhook_username: str
    bitbucket_dc_webhook_password: str
    created_at: datetime
    updated_at: datetime

    def matches_repo(self, repo_full_name: str) -> bool:
        configured = self.repo_full_name.strip()
        if not configured:
            return True
        return configured == repo_full_name.strip()

    def decrypted_token(self) -> str:
        return decrypt_secrets_dict(self.encrypted_token).get("token", "")


class RepoIntegrationRepository:
    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def list_all(self) -> list[RepoIntegrationRow]:
        rows = await self._conn.fetch(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            ORDER BY repo_full_name ASC NULLS FIRST, name ASC
            """
        )
        return [_row_to_repo_integration(row) for row in rows]

    async def list_for_team(self, team_id: UUID) -> list[RepoIntegrationRow]:
        rows = await self._conn.fetch(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE team_id = $1
            ORDER BY repo_full_name ASC NULLS FIRST, name ASC
            """,
            team_id,
        )
        return [_row_to_repo_integration(row) for row in rows]

    async def list_for_team_paginated(
        self,
        team_id: UUID,
        *,
        search: str = "",
        enabled: bool | None = None,
        limit: int,
        offset: int,
    ) -> list[RepoIntegrationRow]:
        clauses = ["team_id = $1"]
        args: list[object] = [team_id]
        idx = 2
        if search:
            pattern = f"%{search}%"
            clauses.append(f"(repo_full_name ILIKE ${idx} OR name ILIKE ${idx})")
            args.append(pattern)
            idx += 1
        if enabled is not None:
            clauses.append(f"enabled = ${idx}")
            args.append(enabled)
            idx += 1
        args.extend([limit, offset])
        query = f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE {" AND ".join(clauses)}
            ORDER BY repo_full_name ASC NULLS FIRST, name ASC
            LIMIT ${idx} OFFSET ${idx + 1}
        """
        rows = await self._conn.fetch(query, *args)
        return [_row_to_repo_integration(row) for row in rows]

    async def count_for_team(
        self,
        team_id: UUID,
        *,
        search: str = "",
        enabled: bool | None = None,
    ) -> int:
        clauses = ["team_id = $1"]
        args: list[object] = [team_id]
        idx = 2
        if search:
            pattern = f"%{search}%"
            clauses.append(f"(repo_full_name ILIKE ${idx} OR name ILIKE ${idx})")
            args.append(pattern)
            idx += 1
        if enabled is not None:
            clauses.append(f"enabled = ${idx}")
            args.append(enabled)
        query = f"""
            SELECT COUNT(*)::int FROM repo_integrations
            WHERE {" AND ".join(clauses)}
        """
        return await self._conn.fetchval(query, *args) or 0

    async def list_for_teams(
        self, team_ids: list[UUID]
    ) -> list[tuple[RepoIntegrationRow, UUID, str]]:
        if not team_ids:
            return []
        rows = await self._conn.fetch(
            """
            SELECT ri.id, ri.team_id, ri.connection_id, ri.credential_method,
                   ri.encrypted_token, ri.external_repo_id, ri.name,
                   ri.git_provider, ri.repo_full_name, ri.llm_provider_id,
                   ri.github_webhook_secret, ri.system_prompt, ri.enabled,
                   ri.ado_organization, ri.ado_project,
                   ri.ado_webhook_username, ri.ado_webhook_password,
                   ri.ado_service_hook_ids,
                   ri.gitlab_base_url, ri.gitlab_webhook_secret,
                   ri.bitbucket_webhook_secret, ri.bitbucket_dc_base_url,
                   ri.bitbucket_dc_webhook_username, ri.bitbucket_dc_webhook_password,
                   ri.created_at, ri.updated_at, t.name AS team_name
            FROM repo_integrations ri
            JOIN teams t ON t.id = ri.team_id
            WHERE ri.team_id = ANY($1::uuid[])
            ORDER BY t.name ASC, ri.repo_full_name ASC NULLS FIRST, ri.name ASC
            """,
            team_ids,
        )
        return [
            (
                _row_to_repo_integration(row),
                row["team_id"],
                row["team_name"],
            )
            for row in rows
        ]

    async def list_for_teams_paginated(
        self,
        team_ids: list[UUID],
        *,
        search: str = "",
        filter_team_ids: list[UUID] | None = None,
        enabled: bool | None = None,
        git_provider: str | None = None,
        limit: int,
        offset: int,
    ) -> list[tuple[RepoIntegrationRow, UUID, str]]:
        if not team_ids:
            return []
        scoped_ids = team_ids
        if filter_team_ids:
            allowed = set(team_ids)
            scoped_ids = [tid for tid in filter_team_ids if tid in allowed]
            if not scoped_ids:
                return []
        clauses = ["ri.team_id = ANY($1::uuid[])"]
        args: list[object] = [scoped_ids]
        idx = 2
        if search:
            pattern = f"%{search}%"
            clauses.append(
                f"(ri.repo_full_name ILIKE ${idx} OR ri.name ILIKE ${idx} "
                f"OR t.name ILIKE ${idx})"
            )
            args.append(pattern)
            idx += 1
        if enabled is not None:
            clauses.append(f"ri.enabled = ${idx}")
            args.append(enabled)
            idx += 1
        if git_provider:
            clauses.append(f"ri.git_provider = ${idx}")
            args.append(git_provider)
            idx += 1
        args.extend([limit, offset])
        query = f"""
            SELECT ri.id, ri.team_id, ri.connection_id, ri.credential_method,
                   ri.encrypted_token, ri.external_repo_id, ri.name,
                   ri.git_provider, ri.repo_full_name, ri.llm_provider_id,
                   ri.github_webhook_secret, ri.system_prompt, ri.enabled,
                   ri.ado_organization, ri.ado_project,
                   ri.ado_webhook_username, ri.ado_webhook_password,
                   ri.ado_service_hook_ids,
                   ri.gitlab_base_url, ri.gitlab_webhook_secret,
                   ri.bitbucket_webhook_secret, ri.bitbucket_dc_base_url,
                   ri.bitbucket_dc_webhook_username, ri.bitbucket_dc_webhook_password,
                   ri.created_at, ri.updated_at, t.name AS team_name
            FROM repo_integrations ri
            JOIN teams t ON t.id = ri.team_id
            WHERE {" AND ".join(clauses)}
            ORDER BY t.name ASC, ri.repo_full_name ASC NULLS FIRST, ri.name ASC
            LIMIT ${idx} OFFSET ${idx + 1}
        """
        rows = await self._conn.fetch(query, *args)
        return [
            (
                _row_to_repo_integration(row),
                row["team_id"],
                row["team_name"],
            )
            for row in rows
        ]

    async def count_for_teams(
        self,
        team_ids: list[UUID],
        *,
        search: str = "",
        filter_team_ids: list[UUID] | None = None,
        enabled: bool | None = None,
        git_provider: str | None = None,
    ) -> int:
        if not team_ids:
            return 0
        scoped_ids = team_ids
        if filter_team_ids:
            allowed = set(team_ids)
            scoped_ids = [tid for tid in filter_team_ids if tid in allowed]
            if not scoped_ids:
                return 0
        clauses = ["ri.team_id = ANY($1::uuid[])"]
        args: list[object] = [scoped_ids]
        idx = 2
        if search:
            pattern = f"%{search}%"
            clauses.append(
                f"(ri.repo_full_name ILIKE ${idx} OR ri.name ILIKE ${idx} "
                f"OR t.name ILIKE ${idx})"
            )
            args.append(pattern)
            idx += 1
        if enabled is not None:
            clauses.append(f"ri.enabled = ${idx}")
            args.append(enabled)
            idx += 1
        if git_provider:
            clauses.append(f"ri.git_provider = ${idx}")
            args.append(git_provider)
        query = f"""
            SELECT COUNT(*)::int
            FROM repo_integrations ri
            JOIN teams t ON t.id = ri.team_id
            WHERE {" AND ".join(clauses)}
        """
        return await self._conn.fetchval(query, *args) or 0

    async def get(self, integration_id: UUID) -> RepoIntegrationRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations WHERE id = $1
            """,
            integration_id,
        )
        return _row_to_repo_integration(row) if row else None

    async def get_with_team(
        self, integration_id: UUID
    ) -> tuple[RepoIntegrationRow, UUID] | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE id = $1
            """,
            integration_id,
        )
        if row is None:
            return None
        integration = _row_to_repo_integration(row)
        return integration, integration.team_id

    async def resolve_for_repo(
        self,
        repo_full_name: str,
        *,
        team_id: UUID | None = None,
    ) -> RepoIntegrationRow | None:
        if team_id is not None:
            exact = await self._conn.fetchrow(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM repo_integrations
                WHERE enabled = true
                  AND team_id = $1
                  AND repo_full_name = $2
                LIMIT 1
                """,
                team_id,
                repo_full_name.strip(),
            )
            if exact:
                return _row_to_repo_integration(exact)
            catch_all = await self._conn.fetchrow(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM repo_integrations
                WHERE enabled = true AND team_id = $1 AND repo_full_name = ''
                LIMIT 1
                """,
                team_id,
            )
            return _row_to_repo_integration(catch_all) if catch_all else None

        exact = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE enabled = true AND repo_full_name = $1
            LIMIT 1
            """,
            repo_full_name.strip(),
        )
        if exact:
            return _row_to_repo_integration(exact)

        catch_all = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE enabled = true AND repo_full_name = ''
            LIMIT 1
            """
        )
        return _row_to_repo_integration(catch_all) if catch_all else None

    async def resolve_for_github_app_connection(
        self,
        *,
        connection_id: UUID,
        repo_full_name: str,
    ) -> RepoIntegrationRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM repo_integrations
            WHERE enabled = true
              AND connection_id = $1
              AND repo_full_name = $2
            LIMIT 1
            """,
            connection_id,
            repo_full_name.strip(),
        )
        return _row_to_repo_integration(row) if row else None

    async def create(
        self,
        *,
        team_id: UUID,
        credential_method: str,
        connection_id: UUID | None = None,
        token: str = "",
        external_repo_id: str = "",
        name: str,
        git_provider: str,
        repo_full_name: str,
        github_webhook_secret: str,
        system_prompt: str = "",
        enabled: bool = True,
        ado_organization: str = "",
        ado_project: str = "",
        ado_webhook_username: str = "",
        ado_webhook_password: str = "",
        gitlab_base_url: str = "",
        gitlab_webhook_secret: str = "",
        bitbucket_webhook_secret: str = "",
        bitbucket_dc_base_url: str = "",
        bitbucket_dc_webhook_username: str = "",
        bitbucket_dc_webhook_password: str = "",
        llm_provider_id: UUID | None = None,
    ) -> RepoIntegrationRow:
        encrypted_token = (
            encrypt_secrets_dict({"token": token.strip()})
            if credential_method == "pat"
            else {}
        )
        row = await self._conn.fetchrow(
            f"""
            INSERT INTO repo_integrations (
                team_id, connection_id, credential_method, encrypted_token,
                external_repo_id, name, git_provider,
                repo_full_name, llm_provider_id, github_webhook_secret, system_prompt,
                enabled, ado_organization, ado_project,
                ado_webhook_username, ado_webhook_password,
                gitlab_base_url, gitlab_webhook_secret,
                bitbucket_webhook_secret, bitbucket_dc_base_url,
                bitbucket_dc_webhook_username, bitbucket_dc_webhook_password
            )
            VALUES (
                $1, $2, $3, $4::jsonb, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14,
                $15, $16, $17, $18, $19, $20, $21, $22
            )
            RETURNING {_SELECT_COLUMNS}
            """,
            team_id,
            connection_id,
            credential_method,
            json.dumps(encrypted_token),
            external_repo_id.strip(),
            name,
            git_provider,
            repo_full_name.strip(),
            llm_provider_id,
            github_webhook_secret,
            system_prompt,
            enabled,
            ado_organization,
            ado_project,
            ado_webhook_username,
            ado_webhook_password,
            gitlab_base_url,
            gitlab_webhook_secret,
            bitbucket_webhook_secret,
            bitbucket_dc_base_url,
            bitbucket_dc_webhook_username,
            bitbucket_dc_webhook_password,
        )
        if row is None:
            msg = "failed to create repo integration"
            raise RuntimeError(msg)
        return _row_to_repo_integration(row)

    async def update(
        self,
        integration_id: UUID,
        *,
        connection_id: UUID | None = None,
        external_repo_id: str | None = None,
        name: str | None = None,
        git_provider: str | None = None,
        repo_full_name: str | None = None,
        github_webhook_secret: str | None = None,
        system_prompt: str | None = None,
        enabled: bool | None = None,
        clear_webhook_secret: bool = False,
        ado_organization: str | None = None,
        ado_project: str | None = None,
        ado_webhook_username: str | None = None,
        ado_webhook_password: str | None = None,
        ado_service_hook_ids: list[str] | None = None,
        clear_ado_webhook_password: bool = False,
        gitlab_base_url: str | None = None,
        gitlab_webhook_secret: str | None = None,
        clear_gitlab_webhook_secret: bool = False,
        bitbucket_webhook_secret: str | None = None,
        clear_bitbucket_webhook_secret: bool = False,
        bitbucket_dc_base_url: str | None = None,
        bitbucket_dc_webhook_username: str | None = None,
        bitbucket_dc_webhook_password: str | None = None,
        clear_bitbucket_dc_webhook_password: bool = False,
        token: str | None = None,
        clear_token: bool = False,
        llm_provider_id: UUID | None = None,
        clear_llm_provider_id: bool = False,
    ) -> RepoIntegrationRow:
        current = await self.get(integration_id)
        if current is None:
            msg = f"repo integration not found: {integration_id}"
            raise ValueError(msg)

        resolved_llm = current.llm_provider_id
        if clear_llm_provider_id:
            resolved_llm = None
        elif llm_provider_id is not None:
            resolved_llm = llm_provider_id

        ado_service_hook_ids_json = (
            json.dumps(ado_service_hook_ids)
            if ado_service_hook_ids is not None
            else None
        )
        resolved_token_json = None
        if clear_token:
            resolved_token_json = json.dumps({})
        elif token is not None:
            resolved_token_json = json.dumps(
                encrypt_secrets_dict({"token": token.strip()})
            )

        row = await self._conn.fetchrow(
            f"""
            UPDATE repo_integrations
            SET connection_id = COALESCE($2, connection_id),
                external_repo_id = COALESCE($3, external_repo_id),
                name = $4,
                git_provider = $5,
                repo_full_name = $6,
                llm_provider_id = $19,
                github_webhook_secret = CASE
                    WHEN $13 THEN '' ELSE COALESCE($7, github_webhook_secret)
                END,
                system_prompt = COALESCE($8, system_prompt),
                enabled = $9,
                ado_organization = COALESCE($10, ado_organization),
                ado_project = COALESCE($11, ado_project),
                ado_webhook_username = COALESCE($14, ado_webhook_username),
                ado_webhook_password = CASE
                    WHEN $15 THEN '' ELSE COALESCE($12, ado_webhook_password)
                END,
                ado_service_hook_ids = COALESCE($26::jsonb, ado_service_hook_ids),
                gitlab_base_url = COALESCE($16, gitlab_base_url),
                gitlab_webhook_secret = CASE
                    WHEN $17 THEN '' ELSE COALESCE($18, gitlab_webhook_secret)
                END,
                bitbucket_webhook_secret = CASE
                    WHEN $20 THEN '' ELSE COALESCE($21, bitbucket_webhook_secret)
                END,
                bitbucket_dc_base_url = COALESCE($22, bitbucket_dc_base_url),
                bitbucket_dc_webhook_username = COALESCE(
                    $23, bitbucket_dc_webhook_username
                ),
                bitbucket_dc_webhook_password = CASE
                    WHEN $24 THEN '' ELSE COALESCE($25, bitbucket_dc_webhook_password)
                END,
                encrypted_token = CASE
                    WHEN $27::jsonb IS NOT NULL THEN $27::jsonb
                    ELSE encrypted_token
                END,
                updated_at = now()
            WHERE id = $1
            RETURNING {_SELECT_COLUMNS}
            """,
            integration_id,
            connection_id,
            external_repo_id,
            name if name is not None else current.name,
            git_provider if git_provider is not None else current.git_provider,
            repo_full_name.strip()
            if repo_full_name is not None
            else current.repo_full_name,
            github_webhook_secret,
            system_prompt,
            enabled if enabled is not None else current.enabled,
            ado_organization,
            ado_project,
            ado_webhook_password,
            clear_webhook_secret,
            ado_webhook_username,
            clear_ado_webhook_password,
            gitlab_base_url,
            clear_gitlab_webhook_secret,
            gitlab_webhook_secret,
            resolved_llm,
            clear_bitbucket_webhook_secret,
            bitbucket_webhook_secret,
            bitbucket_dc_base_url,
            bitbucket_dc_webhook_username,
            clear_bitbucket_dc_webhook_password,
            bitbucket_dc_webhook_password,
            ado_service_hook_ids_json,
            resolved_token_json,
        )
        if row is None:
            msg = "failed to update repo integration"
            raise RuntimeError(msg)
        return _row_to_repo_integration(row)

    async def delete(self, integration_id: UUID) -> None:
        await self._conn.execute(
            "DELETE FROM repo_integrations WHERE id = $1",
            integration_id,
        )


def _parse_service_hook_ids(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw if str(item).strip()]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    return []


def _parse_encrypted_token(raw: object) -> dict[str, str]:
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


def _row_to_repo_integration(row: asyncpg.Record) -> RepoIntegrationRow:
    return RepoIntegrationRow(
        id=row["id"],
        team_id=row["team_id"],
        connection_id=row["connection_id"],
        credential_method=row["credential_method"],
        encrypted_token=_parse_encrypted_token(row["encrypted_token"]),
        external_repo_id=row["external_repo_id"],
        name=row["name"],
        git_provider=row["git_provider"],
        repo_full_name=row["repo_full_name"],
        llm_provider_id=row["llm_provider_id"],
        github_webhook_secret=row["github_webhook_secret"],
        system_prompt=row["system_prompt"],
        enabled=row["enabled"],
        ado_organization=row["ado_organization"],
        ado_project=row["ado_project"],
        ado_webhook_username=row["ado_webhook_username"],
        ado_webhook_password=row["ado_webhook_password"],
        ado_service_hook_ids=_parse_service_hook_ids(row["ado_service_hook_ids"]),
        gitlab_base_url=row["gitlab_base_url"],
        gitlab_webhook_secret=row["gitlab_webhook_secret"],
        bitbucket_webhook_secret=row["bitbucket_webhook_secret"],
        bitbucket_dc_base_url=row["bitbucket_dc_base_url"],
        bitbucket_dc_webhook_username=row["bitbucket_dc_webhook_username"],
        bitbucket_dc_webhook_password=row["bitbucket_dc_webhook_password"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
