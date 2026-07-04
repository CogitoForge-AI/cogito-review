from __future__ import annotations

import time
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.bitbucket_oauth_tokens import (
    clear_bitbucket_oauth_token_cache,
    get_bitbucket_oauth_access_token,
)


def _connection(**overrides) -> GitProviderConnectionRow:
    now = __import__("datetime").datetime.now(__import__("datetime").UTC)
    defaults = {
        "id": uuid4(),
        "team_id": uuid4(),
        "git_provider": "bitbucket",
        "instance_url": "acme-corp",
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
    return GitProviderConnectionRow(**defaults)


@pytest.mark.asyncio
async def test_get_bitbucket_oauth_access_token_uses_valid_cached_secret() -> None:
    clear_bitbucket_oauth_token_cache()
    connection = _connection(
        encrypted_secrets={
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
        token = await get_bitbucket_oauth_access_token(None, connection)
    assert token == "access-123"
