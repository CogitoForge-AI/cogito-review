import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.system_settings import invalidate_system_settings_cache


@pytest.mark.integration
@pytest.mark.asyncio
async def test_bitbucket_oauth_redirect_uri_endpoint(
    admin_client_with_db: AsyncClient,
) -> None:
    response = await admin_client_with_db.get("/api/v1/bitbucket/oauth/redirect-uri")
    assert response.status_code == 200
    redirect_uri = response.json()["redirect_uri"]
    assert redirect_uri.endswith("/api/v1/bitbucket/oauth/callback")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_bitbucket_oauth_redirect_uri_works_after_cache_invalidation(
    admin_client_with_db: AsyncClient,
) -> None:
    invalidate_system_settings_cache()
    response = await admin_client_with_db.get("/api/v1/bitbucket/oauth/redirect-uri")
    assert response.status_code == 200
    assert response.json()["redirect_uri"].endswith("/api/v1/bitbucket/oauth/callback")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_bitbucket_oauth_authorize_url_requires_manage_permission(
    member_client_with_db: AsyncClient,
) -> None:
    response = await member_client_with_db.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/bitbucket/oauth/authorize-url",
        json={
            "workspace": "acme-corp",
            "client_id": "oauth-key",
            "client_secret": "oauth-secret",
        },
    )
    assert response.status_code == 403


@pytest.mark.integration
@pytest.mark.asyncio
async def test_bitbucket_oauth_authorize_url_returns_redirect_url(
    admin_client_with_db: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    with patch(
        "app.services.git_connection_flows.bitbucket_oauth_flow.store_pending_bitbucket_oauth",
        AsyncMock(return_value=None),
    ):
        response = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/bitbucket/oauth/authorize-url",
            json={
                "workspace": "acme-corp",
                "client_id": f"oauth-{suffix}",
                "client_secret": "oauth-secret",
            },
        )
    assert response.status_code == 200, response.text
    assert "oauth2/authorize" in response.json()["url"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_bitbucket_oauth_callback_redirects_to_frontend(
    admin_client_with_db: AsyncClient,
) -> None:
    team_id = DEFAULT_TEAM_ID
    with (
        patch(
            "app.api.v1.bitbucket_oauth.verify_oauth_state",
            return_value=(team_id, uuid.uuid4(), "pending-key"),
        ),
        patch(
            "app.api.v1.bitbucket_oauth.complete_bitbucket_oauth_connection",
            AsyncMock(return_value={"id": str(uuid.uuid4())}),
        ),
    ):
        response = await admin_client_with_db.get(
            "/api/v1/bitbucket/oauth/callback",
            params={"code": "oauth-code", "state": "signed-state"},
            follow_redirects=False,
        )
    assert response.status_code == 302
    assert "connected=bitbucket" in response.headers["location"]
