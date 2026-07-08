from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from coreview_shared.git.github_oauth import (
    GitHubOAuthError,
    build_authorize_url,
    exchange_authorization_code,
    get_current_user,
    refresh_access_token,
    revoke_oauth_token,
)


def test_build_authorize_url_includes_scopes_and_state() -> None:
    url = build_authorize_url(
        client_id="Iv1.test",
        redirect_uri="http://localhost:8000/api/v1/github/oauth/callback",
        state="signed-state",
    )
    assert "client_id=Iv1.test" in url
    assert "state=signed-state" in url
    assert "scope=repo" in url
    assert "read%3Auser" in url
    assert "admin%3Arepo_hook" in url
    assert url.startswith("https://github.com/login/oauth/authorize?")


@pytest.mark.asyncio
async def test_exchange_authorization_code_parses_tokens() -> None:
    token_response = MagicMock()
    token_response.status_code = 200
    token_response.json.return_value = {
        "access_token": "gho_token",
        "refresh_token": "ghr_refresh",
        "expires_in": 28800,
        "token_type": "bearer",
        "scope": "repo,read:user",
    }

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post.return_value = token_response
        mock_client_cls.return_value = mock_client

        tokens = await exchange_authorization_code(
            client_id="Iv1.test",
            client_secret="secret",
            code="auth-code",
            redirect_uri="http://localhost:8000/callback",
        )

    assert tokens.access_token == "gho_token"
    assert tokens.refresh_token == "ghr_refresh"
    assert tokens.expires_at > 0
    call_args = mock_client.post.await_args
    assert call_args.args[0] == "https://github.com/login/oauth/access_token"
    assert call_args.kwargs["headers"] == {"Accept": "application/json"}


@pytest.mark.asyncio
async def test_exchange_authorization_code_requires_refresh_token() -> None:
    token_response = MagicMock()
    token_response.status_code = 200
    token_response.json.return_value = {
        "access_token": "gho_token",
        "expires_in": 28800,
    }

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post.return_value = token_response
        mock_client_cls.return_value = mock_client

        with pytest.raises(ValueError, match="refresh_token"):
            await exchange_authorization_code(
                client_id="Iv1.test",
                client_secret="secret",
                code="auth-code",
                redirect_uri="http://localhost:8000/callback",
            )


@pytest.mark.asyncio
async def test_refresh_access_token_posts_grant_type() -> None:
    token_response = MagicMock()
    token_response.status_code = 200
    token_response.json.return_value = {
        "access_token": "gho_new",
        "refresh_token": "ghr_new",
        "expires_in": 28800,
    }

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post.return_value = token_response
        mock_client_cls.return_value = mock_client

        tokens = await refresh_access_token(
            client_id="Iv1.test",
            client_secret="secret",
            refresh_token="ghr_old",
        )

    assert tokens.access_token == "gho_new"
    assert mock_client.post.await_args.kwargs["data"]["grant_type"] == "refresh_token"


@pytest.mark.asyncio
async def test_revoke_oauth_token_deletes_application_token() -> None:
    revoke_response = MagicMock()
    revoke_response.status_code = 204

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.delete.return_value = revoke_response
        mock_client_cls.return_value = mock_client

        await revoke_oauth_token(
            client_id="Iv1.test",
            client_secret="secret",
            token="gho_token",
        )

    call_args = mock_client.delete.await_args
    assert call_args.args[0] == "https://api.github.com/applications/Iv1.test/token"
    assert call_args.kwargs["json"] == {"access_token": "gho_token"}
    assert call_args.kwargs["auth"] == ("Iv1.test", "secret")


@pytest.mark.asyncio
async def test_get_current_user_returns_login() -> None:
    user_response = MagicMock()
    user_response.status_code = 200
    user_response.json.return_value = {
        "id": 1,
        "login": "octocat",
        "name": "The Octocat",
    }

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get.return_value = user_response
        mock_client_cls.return_value = mock_client

        user = await get_current_user("gho_token")

    assert user.login == "octocat"
    assert user.id == 1


@pytest.mark.asyncio
async def test_oauth_error_maps_invalid_client() -> None:
    error_response = MagicMock()
    error_response.status_code = 401
    error_response.json.return_value = {
        "error": "invalid_client",
        "error_description": "Bad credentials",
    }

    with patch("coreview_shared.git.github_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post.return_value = error_response
        mock_client_cls.return_value = mock_client

        with pytest.raises(GitHubOAuthError, match="rejected the OAuth application"):
            await exchange_authorization_code(
                client_id="Iv1.test",
                client_secret="bad",
                code="code",
                redirect_uri="http://localhost/callback",
            )
