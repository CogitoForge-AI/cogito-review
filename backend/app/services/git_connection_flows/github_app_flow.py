from __future__ import annotations

import logging
from uuid import UUID

from coreview_shared.git.github_app import get_installation, list_app_installations

from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    GitConnectionResponse,
    GitHubAppInstallUrlResponse,
)
from app.services.git_connection_flows.finalize import (
    GitConnectionRevokeOutcome,
    disable_linked_integrations,
    finalize_connection_revoke,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.github_app_pending import (
    consume_pending_github_app_install,
    get_pending_github_app_install,
    store_pending_github_app_install,
)
from app.services.github_app_state import create_github_app_install_state
from app.services.github_app_tokens import clear_installation_token_cache
from app.services.system_settings import (
    github_app_configured,
    load_github_app_credentials,
)

logger = logging.getLogger(__name__)


class GithubAppFlow:
    async def is_configured(self, conn) -> bool:
        return await github_app_configured(conn)

    async def build_install_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
    ) -> GitHubAppInstallUrlResponse:
        if not await self.is_configured(conn):
            msg = "GitHub App is not configured on the server"
            raise ValueError(msg)
        team = await TeamRepository(conn).get(team_id)
        if team is None:
            msg = "team not found"
            raise ValueError(msg)
        credentials = await load_github_app_credentials(conn)
        state = create_github_app_install_state(team_id=team_id, user_id=user_id)
        await store_pending_github_app_install(team_id=team_id, user_id=user_id)
        slug = credentials.github_app_slug.strip()
        url = f"https://github.com/apps/{slug}/installations/new?state={state}"
        return GitHubAppInstallUrlResponse(url=url)

    async def complete_install(
        self,
        conn,
        *,
        installation_id: int,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse:
        if not await self.is_configured(conn):
            msg = "GitHub App is not configured on the server"
            raise ValueError(msg)
        credentials = await load_github_app_credentials(conn)
        installation = await get_installation(
            credentials.github_app_id.strip(),
            credentials.github_app_private_key.strip(),
            installation_id,
        )
        repo = GitProviderConnectionRepository(conn)
        await repo.revoke_active_for_team_provider(
            team_id=team_id,
            git_provider="github",
            instance_url="",
            auth_type="app",
        )
        row = await repo.create(
            team_id=team_id,
            git_provider="github",
            instance_url="",
            auth_type="app",
            secrets={},
            external_account_id=installation.account_login,
            installation_id=installation.installation_id,
            connected_by_user_id=connected_by_user_id,
        )
        provider = get_git_connection_provider(row)
        result = await provider.validate_connection(row)
        if not result.ok:
            await conn.execute(
                "DELETE FROM git_provider_connections WHERE id = $1",
                row.id,
            )
            from app.services.git_credential_validation import (
                GitCredentialValidationError,
            )

            raise GitCredentialValidationError(result)
        clear_installation_token_cache(installation.installation_id)
        logger.info(
            "Created GitHub App connection %s for team %s installation %s",
            row.id,
            team_id,
            installation_id,
        )
        from app.services.git_connections import to_git_connection_response

        return await to_git_connection_response(conn, row)

    async def _active_connection(
        self,
        conn,
        team_id: UUID,
    ) -> GitProviderConnectionRow | None:
        rows = await GitProviderConnectionRepository(conn).list_for_team(team_id)
        for row in rows:
            if row.git_provider == "github" and row.auth_type == "app":
                return row
        return None

    async def _resolve_unlinked_installation_id(self, conn) -> int | None:
        credentials = await load_github_app_credentials(conn)
        app_id = credentials.github_app_id.strip()
        private_key = credentials.github_app_private_key.strip()
        installations = await list_app_installations(app_id, private_key)
        if not installations:
            return None
        repo = GitProviderConnectionRepository(conn)
        linked_ids = await repo.list_active_github_installation_ids()
        unlinked = [
            installation.installation_id
            for installation in installations
            if installation.installation_id not in linked_ids
        ]
        if not unlinked:
            return None
        return unlinked[-1]

    async def finish_install(
        self,
        conn,
        *,
        team_id: UUID,
        connected_by_user_id: UUID,
    ) -> GitConnectionResponse:
        if not await self.is_configured(conn):
            msg = "GitHub App is not configured on the server"
            raise ValueError(msg)

        existing = await self._active_connection(conn, team_id)
        if existing is not None:
            from app.services.git_connections import to_git_connection_response

            return await to_git_connection_response(conn, existing)

        pending = await get_pending_github_app_install(team_id)
        installation_id = await self._resolve_unlinked_installation_id(conn)
        if installation_id is None:
            msg = (
                "No GitHub App installation found. Complete installation on GitHub, "
                "then return to this page."
            )
            raise ValueError(msg)

        return await self.complete_install(
            conn,
            installation_id=installation_id,
            team_id=team_id,
            connected_by_user_id=pending.user_id if pending else connected_by_user_id,
        )

    async def complete_install_from_webhook(
        self,
        conn,
        *,
        installation_id: int,
    ) -> GitConnectionResponse | None:
        pending = await consume_pending_github_app_install()
        if pending is None:
            logger.info(
                "Ignoring GitHub App installation %s webhook without pending install",
                installation_id,
            )
            return None

        existing = await GitProviderConnectionRepository(
            conn
        ).get_active_by_installation_id(installation_id)
        if existing is not None:
            from app.services.git_connections import to_git_connection_response

            return await to_git_connection_response(conn, existing)

        return await self.complete_install(
            conn,
            installation_id=installation_id,
            team_id=pending.team_id,
            connected_by_user_id=pending.user_id,
        )

    async def revoke_connection(
        self,
        connection: GitProviderConnectionRow,
    ) -> GitConnectionRevokeOutcome:
        if connection.installation_id is not None:
            clear_installation_token_cache(connection.installation_id)
        return GitConnectionRevokeOutcome()

    async def revoke_by_installation_id(self, conn, installation_id: int) -> None:
        repo = GitProviderConnectionRepository(conn)
        connection = await repo.get_active_by_installation_id(installation_id)
        if connection is None:
            return
        await self.revoke_connection(connection)
        await disable_linked_integrations(conn, connection.id)
        await finalize_connection_revoke(conn, connection.id)
        logger.info(
            "Revoked GitHub App connection %s for deleted installation %s",
            connection.id,
            installation_id,
        )
