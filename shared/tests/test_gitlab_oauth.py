from __future__ import annotations

import pytest

from coreview_shared.git.gitlab_oauth import (
    build_authorize_url,
    generate_pkce_pair,
    normalize_gitlab_instance_url,
    validate_gitlab_instance,
)


def test_normalize_gitlab_instance_url_cloud_default() -> None:
    assert normalize_gitlab_instance_url("") == ""
    assert normalize_gitlab_instance_url("   ") == ""


def test_normalize_gitlab_instance_url_https() -> None:
    assert (
        normalize_gitlab_instance_url("https://gitlab.example.com/")
        == "https://gitlab.example.com"
    )


def test_normalize_gitlab_instance_url_http_allowed() -> None:
    assert (
        normalize_gitlab_instance_url("http://gitlab.internal/")
        == "http://gitlab.internal"
    )


def test_normalize_gitlab_instance_url_adds_https_when_missing() -> None:
    assert (
        normalize_gitlab_instance_url("gitlab.example.com")
        == "https://gitlab.example.com"
    )


def test_generate_pkce_pair_is_valid_s256() -> None:
    pair = generate_pkce_pair()
    assert pair.code_verifier
    assert pair.code_challenge
    assert "=" not in pair.code_challenge


def test_build_authorize_url_confidential_without_pkce() -> None:
    url = build_authorize_url(
        instance_url="https://gitlab.com",
        client_id="app-id",
        redirect_uri="http://localhost:8000/api/v1/gitlab/oauth/callback",
        state="signed-state",
    )
    assert "client_id=app-id" in url
    assert "code_challenge" not in url
    assert "scope=api+read_repository+read_user" in url
    assert url.startswith("https://gitlab.com/oauth/authorize?")


def test_build_authorize_url_pkce_when_challenge_provided() -> None:
    url = build_authorize_url(
        instance_url="https://gitlab.com",
        client_id="app-id",
        redirect_uri="http://localhost:8000/api/v1/gitlab/oauth/callback",
        state="signed-state",
        code_challenge="challenge",
    )
    assert "code_challenge=challenge" in url
    assert "code_challenge_method=S256" in url


@pytest.mark.asyncio
async def test_validate_gitlab_instance_gitlab_com() -> None:
    await validate_gitlab_instance("")


@pytest.mark.asyncio
async def test_revoke_oauth_token_posts_to_revoke_endpoint() -> None:
    from unittest.mock import AsyncMock, MagicMock, patch

    from coreview_shared.git.gitlab_oauth import revoke_oauth_token

    revoke_response = MagicMock()
    revoke_response.status_code = 200

    with patch("coreview_shared.git.gitlab_oauth.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post.return_value = revoke_response
        mock_client_cls.return_value = mock_client

        await revoke_oauth_token(
            instance_url="https://gitlab.com",
            client_id="client-id",
            client_secret="client-secret",
            token="refresh-token",
        )

    mock_client.post.assert_awaited_once()
    call_args = mock_client.post.await_args
    assert call_args.args[0] == "https://gitlab.com/oauth/revoke"
    assert call_args.kwargs["data"] == {
        "client_id": "client-id",
        "client_secret": "client-secret",
        "token": "refresh-token",
    }
