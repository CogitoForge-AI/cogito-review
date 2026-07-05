import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.system_settings import invalidate_system_settings_cache


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_redirect_uri_endpoint(
    admin_client_with_db: AsyncClient,
) -> None:
    response = await admin_client_with_db.get("/api/v1/gitlab/oauth/redirect-uri")
    assert response.status_code == 200
    redirect_uri = response.json()["redirect_uri"]
    assert redirect_uri.endswith("/api/v1/gitlab/oauth/callback")
    assert "://api:" not in redirect_uri


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_redirect_uri_works_after_cache_invalidation(
    admin_client_with_db: AsyncClient,
) -> None:
    invalidate_system_settings_cache()
    response = await admin_client_with_db.get("/api/v1/gitlab/oauth/redirect-uri")
    assert response.status_code == 200
    assert response.json()["redirect_uri"].endswith("/api/v1/gitlab/oauth/callback")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_authorize_url_works_after_cache_invalidation(
    admin_client_with_db: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    invalidate_system_settings_cache()
    with (
        patch(
            "app.services.git_connection_flows.gitlab_oauth_flow.validate_gitlab_instance",
            AsyncMock(return_value=None),
        ),
        patch(
            "app.services.git_connection_flows.gitlab_oauth_flow.store_pending_gitlab_oauth",
            AsyncMock(return_value=None),
        ),
    ):
        response = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/gitlab/oauth/authorize-url",
            json={
                "instance_url": "",
                "client_id": f"app-{suffix}",
                "client_secret": "app-secret",
            },
        )
    assert response.status_code == 200, response.text
    assert "oauth/authorize" in response.json()["url"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_webhook_provision_status_endpoint(
    admin_client_with_db: AsyncClient,
) -> None:
    response = await admin_client_with_db.get(
        "/api/v1/gitlab/oauth/webhook-provision-status",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["auto_provision_available"] is True
    assert body["public_api_base_url"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_authorize_url_requires_manage_permission(
    member_client_with_db: AsyncClient,
) -> None:
    response = await member_client_with_db.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/gitlab/oauth/authorize-url",
        json={
            "instance_url": "",
            "client_id": "app-id",
            "client_secret": "app-secret",
        },
    )
    assert response.status_code == 403


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_authorize_url_validates_instance(
    admin_client_with_db: AsyncClient,
) -> None:
    with patch(
        "app.services.git_connection_flows.gitlab_oauth_flow.validate_gitlab_instance",
        AsyncMock(side_effect=ValueError("GitLab instance is not reachable")),
    ):
        response = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/gitlab/oauth/authorize-url",
            json={
                "instance_url": "https://gitlab-invalid.example.com",
                "client_id": "app-id",
                "client_secret": "app-secret",
            },
        )
    assert response.status_code == 400
    assert "reachable" in response.json()["detail"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_authorize_url_returns_redirect_url(
    admin_client_with_db: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    with (
        patch(
            "app.services.git_connection_flows.gitlab_oauth_flow.validate_gitlab_instance",
            AsyncMock(return_value=None),
        ),
        patch(
            "app.services.git_connection_flows.gitlab_oauth_flow.store_pending_gitlab_oauth",
            AsyncMock(return_value=None),
        ),
    ):
        response = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/gitlab/oauth/authorize-url",
            json={
                "instance_url": "",
                "client_id": f"app-{suffix}",
                "client_secret": "app-secret",
            },
        )
    assert response.status_code == 200, response.text
    assert "oauth/authorize" in response.json()["url"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_gitlab_oauth_callback_redirects_to_frontend(
    admin_client_with_db: AsyncClient,
) -> None:
    team_id = DEFAULT_TEAM_ID
    with (
        patch(
            "app.api.v1.gitlab_oauth.verify_oauth_state",
            return_value=(team_id, uuid.uuid4(), "pending-key"),
        ),
        patch(
            "app.api.v1.gitlab_oauth.complete_gitlab_oauth_connection",
            AsyncMock(return_value={"id": str(uuid.uuid4())}),
        ),
    ):
        response = await admin_client_with_db.get(
            "/api/v1/gitlab/oauth/callback",
            params={"code": "oauth-code", "state": "signed-state"},
            follow_redirects=False,
        )
    assert response.status_code == 302
    assert (
        f"/teams/{team_id}?tab=git-connections&connected=gitlab"
        in response.headers["location"]
    )
