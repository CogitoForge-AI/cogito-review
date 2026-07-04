from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.services.github_app_tokens import (
    _CachedInstallationToken,
    clear_installation_token_cache,
    get_cached_installation_token,
)
from app.services.system_settings import GithubAppCredentials


async def _fake_run_with_connection(fn):
    return await fn(AsyncMock())


@pytest.mark.asyncio
async def test_get_cached_installation_token_mints_and_caches() -> None:
    clear_installation_token_cache()
    expires_at = datetime.now(tz=UTC) + timedelta(hours=1)
    credentials = GithubAppCredentials(
        github_app_id="123",
        github_app_slug="test-app",
        github_app_private_key="test-key",
        github_app_webhook_secret="secret",
    )
    with (
        patch(
            "app.services.github_app_tokens.run_with_connection",
            side_effect=_fake_run_with_connection,
        ),
        patch(
            "app.services.github_app_tokens.load_github_app_credentials",
            new=AsyncMock(return_value=credentials),
        ),
        patch(
            "app.services.github_app_tokens.create_installation_access_token",
            new=AsyncMock(
                return_value=type(
                    "Token",
                    (),
                    {"token": "ghs_test", "expires_at": expires_at},
                )()
            ),
        ),
    ):
        token1 = await get_cached_installation_token(42)
        token2 = await get_cached_installation_token(42)
    assert token1 == "ghs_test"
    assert token2 == "ghs_test"


@pytest.mark.asyncio
async def test_get_cached_installation_token_refreshes_when_expired() -> None:
    clear_installation_token_cache()
    expired = datetime.now(tz=UTC) - timedelta(minutes=1)
    token_module = __import__(
        "app.services.github_app_tokens",
        fromlist=["_cache"],
    )
    token_module._cache[7] = _CachedInstallationToken(
        token="ghs_old",
        expires_at=expired,
    )
    fresh_expires = datetime.now(tz=UTC) + timedelta(hours=1)
    credentials = GithubAppCredentials(
        github_app_id="123",
        github_app_slug="test-app",
        github_app_private_key="test-key",
        github_app_webhook_secret="secret",
    )
    with (
        patch(
            "app.services.github_app_tokens.run_with_connection",
            side_effect=_fake_run_with_connection,
        ),
        patch(
            "app.services.github_app_tokens.load_github_app_credentials",
            new=AsyncMock(return_value=credentials),
        ),
        patch(
            "app.services.github_app_tokens.create_installation_access_token",
            new=AsyncMock(
                return_value=type(
                    "Token",
                    (),
                    {"token": "ghs_new", "expires_at": fresh_expires},
                )()
            ),
        ),
    ):
        token = await get_cached_installation_token(7)
    assert token == "ghs_new"
    clear_installation_token_cache()
