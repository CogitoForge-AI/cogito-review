from __future__ import annotations

import logging
from uuid import UUID

from coreview_shared.git.gitlab_oauth import (
    build_authorize_url,
    exchange_authorization_code,
    get_current_user,
    revoke_oauth_token,
    validate_gitlab_instance,
)

from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    GitConnectionResponse,
    GitLabOAuthAuthorizeUrlResponse,
)
from app.services.git_connection_flows.finalize import GitConnectionRevokeOutcome
from app.services.git_connection_flows.oauth_state import (
    create_oauth_state,
    verify_oauth_state,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.gitlab_oauth_pending import (
    consume_pending_gitlab_oauth,
    new_pending_key,
    store_pending_gitlab_oauth,
)
from app.services.gitlab_oauth_tokens import (
    clear_gitlab_oauth_token_cache,
    prime_gitlab_oauth_token_cache,
)
from app.services.public_urls import public_api_base_url
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)


class GitLabOAuthFlow:
    async def redirect_uri(self, conn) -> str:
        org = await ensure_organization_settings(conn)
        return f"{public_api_base_url(org)}/api/v1/gitlab/oauth/callback"

    async def build_authorize_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
        instance_url: str,
        client_id: str,
        client_secret: str,
    ) -> GitLabOAuthAuthorizeUrlResponse:
        from app.services.git_connections import _instance_url_for_provider

        team = await TeamRepository(conn).get(team_id)
        if team is None:
            msg = "team not found"
            raise ValueError(msg)

        normalized_instance = _instance_url_for_provider("gitlab", instance_url)
        trimmed_client_id = client_id.strip()
        trimmed_client_secret = client_secret.strip()
        if not trimmed_client_id or not trimmed_client_secret:
            msg = "client_id and client_secret are required"
            raise ValueError(msg)

        await validate_gitlab_instance(normalized_instance)
        pending_key = new_pending_key()
        await store_pending_gitlab_oauth(
            pending_key=pending_key,
            instance_url=normalized_instance,
            client_id=trimmed_client_id,
            client_secret=trimmed_client_secret,
        )
        state = create_oauth_state(
            team_id=team_id,
            user_id=user_id,
            pending_key=pending_key,
        )
        redirect_uri = await self.redirect_uri(conn)
        url = build_authorize_url(
            instance_url=normalized_instance,
            client_id=trimmed_client_id,
            redirect_uri=redirect_uri,
            state=state,
        )
        return GitLabOAuthAuthorizeUrlResponse(url=url)

    async def complete_callback(
        self,
        conn,
        *,
        code: str,
        state: str,
    ) -> GitConnectionResponse:
        team_id, user_id, pending_key = verify_oauth_state(
            state,
            provider_label="GitLab",
        )
        pending = await consume_pending_gitlab_oauth(pending_key)
        if pending is None:
            msg = "GitLab OAuth session expired or not found"
            raise ValueError(msg)

        redirect_uri = await self.redirect_uri(conn)
        tokens = await exchange_authorization_code(
            instance_url=pending["instance_url"],
            client_id=pending["client_id"],
            client_secret=pending["client_secret"],
            code=code,
            redirect_uri=redirect_uri,
        )
        user = await get_current_user(
            tokens.access_token,
            instance_url=pending["instance_url"],
        )

        repo = GitProviderConnectionRepository(conn)
        await repo.revoke_active_for_team_provider(
            team_id=team_id,
            git_provider="gitlab",
            instance_url=pending["instance_url"],
            auth_type="oauth",
        )
        row = await repo.create(
            team_id=team_id,
            git_provider="gitlab",
            instance_url=pending["instance_url"],
            auth_type="oauth",
            secrets={
                "client_id": pending["client_id"],
                "client_secret": pending["client_secret"],
                "access_token": tokens.access_token,
                "refresh_token": tokens.refresh_token,
                "expires_at": str(tokens.expires_at),
            },
            external_account_id=user.username,
            connected_by_user_id=user_id,
        )
        prime_gitlab_oauth_token_cache(
            row.id,
            access_token=tokens.access_token,
            expires_at=tokens.expires_at,
        )
        provider = get_git_connection_provider(row)
        result = await provider.validate_connection(row)
        if not result.ok:
            await conn.execute(
                "DELETE FROM git_provider_connections WHERE id = $1",
                row.id,
            )
            clear_gitlab_oauth_token_cache(row.id)
            from app.services.git_credential_validation import (
                GitCredentialValidationError,
            )

            raise GitCredentialValidationError(result)

        logger.info(
            "Created GitLab OAuth connection %s for team %s instance %s",
            row.id,
            team_id,
            pending["instance_url"] or "gitlab.com",
        )
        from app.services.git_connections import to_git_connection_response

        return await to_git_connection_response(conn, row)

    def clear_token_cache(self, connection_id: UUID) -> None:
        clear_gitlab_oauth_token_cache(connection_id)

    async def revoke_connection(
        self,
        connection,
    ) -> GitConnectionRevokeOutcome:
        secrets = connection.decrypted_secrets()
        await revoke_oauth_token(
            instance_url=connection.instance_url,
            client_id=secrets.get("client_id", ""),
            client_secret=secrets.get("client_secret", ""),
            token=secrets.get("refresh_token") or secrets.get("access_token", ""),
        )
        clear_gitlab_oauth_token_cache(connection.id)
        return GitConnectionRevokeOutcome()
