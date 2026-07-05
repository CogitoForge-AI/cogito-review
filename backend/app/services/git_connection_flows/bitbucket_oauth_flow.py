from __future__ import annotations

import logging
from uuid import UUID

from coreview_shared.git.bitbucket_oauth import (
    build_authorize_url as build_bitbucket_authorize_url,
)
from coreview_shared.git.bitbucket_oauth import (
    exchange_authorization_code as exchange_bitbucket_authorization_code,
)
from coreview_shared.git.bitbucket_oauth import (
    get_current_user as get_bitbucket_current_user,
)
from coreview_shared.git.bitbucket_oauth import (
    normalize_bitbucket_workspace,
    validate_bitbucket_workspace_access,
)

from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.teams import TeamRepository
from app.schemas.git_connection import (
    BitbucketOAuthAuthorizeUrlResponse,
    GitConnectionResponse,
)
from app.services.bitbucket_oauth_pending import (
    consume_pending_bitbucket_oauth,
    store_pending_bitbucket_oauth,
)
from app.services.bitbucket_oauth_pending import (
    new_pending_key as new_bitbucket_pending_key,
)
from app.services.bitbucket_oauth_tokens import (
    clear_bitbucket_oauth_token_cache,
    prime_bitbucket_oauth_token_cache,
)
from app.services.git_connection_flows.finalize import GitConnectionRevokeOutcome
from app.services.git_connection_flows.oauth_state import (
    create_oauth_state,
    verify_oauth_state,
)
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.public_urls import public_api_base_url
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)


class BitbucketOAuthFlow:
    async def redirect_uri(self, conn) -> str:
        org = await ensure_organization_settings(conn)
        return f"{public_api_base_url(org)}/api/v1/bitbucket/oauth/callback"

    async def build_authorize_url(
        self,
        conn,
        team_id: UUID,
        *,
        user_id: UUID,
        workspace: str,
        client_id: str,
        client_secret: str,
    ) -> BitbucketOAuthAuthorizeUrlResponse:
        team = await TeamRepository(conn).get(team_id)
        if team is None:
            msg = "team not found"
            raise ValueError(msg)

        normalized_workspace = normalize_bitbucket_workspace(workspace)
        trimmed_client_id = client_id.strip()
        trimmed_client_secret = client_secret.strip()
        if not trimmed_client_id or not trimmed_client_secret:
            msg = "client_id and client_secret are required"
            raise ValueError(msg)

        pending_key = new_bitbucket_pending_key()
        await store_pending_bitbucket_oauth(
            pending_key=pending_key,
            workspace=normalized_workspace,
            client_id=trimmed_client_id,
            client_secret=trimmed_client_secret,
        )
        state = create_oauth_state(
            team_id=team_id,
            user_id=user_id,
            pending_key=pending_key,
        )
        redirect_uri = await self.redirect_uri(conn)
        url = build_bitbucket_authorize_url(
            client_id=trimmed_client_id,
            redirect_uri=redirect_uri,
            state=state,
        )
        return BitbucketOAuthAuthorizeUrlResponse(url=url)

    async def complete_callback(
        self,
        conn,
        *,
        code: str,
        state: str,
    ) -> GitConnectionResponse:
        team_id, user_id, pending_key = verify_oauth_state(
            state,
            provider_label="Bitbucket",
        )
        pending = await consume_pending_bitbucket_oauth(pending_key)
        if pending is None:
            msg = "Bitbucket OAuth session expired or not found"
            raise ValueError(msg)

        tokens = await exchange_bitbucket_authorization_code(
            client_id=pending["client_id"],
            client_secret=pending["client_secret"],
            code=code,
            redirect_uri=await self.redirect_uri(conn),
        )
        await validate_bitbucket_workspace_access(
            tokens.access_token,
            pending["workspace"],
        )
        user = await get_bitbucket_current_user(tokens.access_token)

        repo = GitProviderConnectionRepository(conn)
        await repo.revoke_active_for_team_provider(
            team_id=team_id,
            git_provider="bitbucket",
            instance_url=pending["workspace"],
            auth_type="oauth",
        )
        row = await repo.create(
            team_id=team_id,
            git_provider="bitbucket",
            instance_url=pending["workspace"],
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
        prime_bitbucket_oauth_token_cache(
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
            clear_bitbucket_oauth_token_cache(row.id)
            logger.warning(
                "Bitbucket OAuth validation failed for team %s workspace %s: %s",
                team_id,
                pending["workspace"],
                result.message,
            )
            from app.services.git_credential_validation import (
                GitCredentialValidationError,
            )

            raise GitCredentialValidationError(result)

        logger.info(
            "Created Bitbucket OAuth connection %s for team %s workspace %s",
            row.id,
            team_id,
            pending["workspace"],
        )
        from app.services.git_connections import to_git_connection_response

        return await to_git_connection_response(conn, row)

    def clear_token_cache(self, connection_id: UUID) -> None:
        clear_bitbucket_oauth_token_cache(connection_id)

    async def revoke_connection(
        self,
        connection,
    ) -> GitConnectionRevokeOutcome:
        clear_bitbucket_oauth_token_cache(connection.id)
        return GitConnectionRevokeOutcome()
