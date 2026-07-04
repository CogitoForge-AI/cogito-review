from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from coreview_shared.git.gitlab_oauth import GitLabOAuthTokens

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.gitlab_oauth_tokens import (
    clear_gitlab_oauth_token_cache,
    get_gitlab_oauth_access_token,
)


def _connection(**overrides) -> GitProviderConnectionRow:
    now = __import__("datetime").datetime.now(__import__("datetime").UTC)
    defaults = {
        "id": uuid4(),
        "team_id": uuid4(),
        "git_provider": "gitlab",
        "instance_url": "",
        "auth_type": "oauth",
        "external_account_id": "alice",
        "installation_id": None,
        "encrypted_secrets": {},
        "connected_by_user_id": None,
        "connected_at": now,
        "revoked_at": None,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    row = GitProviderConnectionRow(**defaults)
    return row


@pytest.mark.asyncio
async def test_get_gitlab_oauth_access_token_uses_valid_cached_secret() -> None:
    clear_gitlab_oauth_token_cache()
    connection = _connection(
        encrypted_secrets={
            "token": "unused",
            "client_id": "id",
            "client_secret": "secret",
            "access_token": "access-123",
            "refresh_token": "refresh-123",
            "expires_at": str(int(time.time()) + 3600),
        }
    )
    with patch.object(
        GitProviderConnectionRow,
        "decrypted_secrets",
        return_value=connection.encrypted_secrets,
    ):
        token = await get_gitlab_oauth_access_token(None, connection)
    assert token == "access-123"


@pytest.mark.asyncio
async def test_get_gitlab_oauth_access_token_refreshes_and_persists() -> None:
    clear_gitlab_oauth_token_cache()
    connection = _connection(
        encrypted_secrets={
            "client_id": "id",
            "client_secret": "secret",
            "access_token": "expired",
            "refresh_token": "refresh-123",
            "expires_at": "1",
        }
    )
    refreshed = GitLabOAuthTokens(
        access_token="fresh-token",
        refresh_token="fresh-refresh",
        expires_at=int(time.time()) + 7200,
    )
    conn = AsyncMock()
    repo = AsyncMock()
    repo.update_secrets = AsyncMock(return_value=connection)
    with (
        patch.object(
            GitProviderConnectionRow,
            "decrypted_secrets",
            return_value=connection.encrypted_secrets,
        ),
        patch(
            "app.services.gitlab_oauth_tokens.refresh_access_token",
            AsyncMock(return_value=refreshed),
        ),
        patch(
            "app.services.gitlab_oauth_tokens.GitProviderConnectionRepository",
            return_value=repo,
        ),
    ):
        token = await get_gitlab_oauth_access_token(conn, connection)
    assert token == "fresh-token"
    repo.update_secrets.assert_awaited_once()
