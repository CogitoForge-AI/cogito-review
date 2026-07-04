from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.repositories.teams import DEFAULT_TEAM_ID


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_status_endpoint(
    admin_client_with_db: AsyncClient,
) -> None:
    response = await admin_client_with_db.get("/api/v1/github/app/status")
    assert response.status_code == 200, response.text
    data = response.json()
    assert "configured" in data
    assert "slug" in data


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_install_url_requires_configuration(
    admin_client_with_db: AsyncClient,
) -> None:
    with patch.object(
        __import__(
            "app.services.git_connection_flows.github_app_flow",
            fromlist=["GithubAppFlow"],
        ).GithubAppFlow,
        "is_configured",
        new=AsyncMock(return_value=False),
    ):
        response = await admin_client_with_db.get(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/github/install-url",
        )
    assert response.status_code == 503, response.text


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_install_url_when_configured(
    admin_client_with_db: AsyncClient,
) -> None:
    from app.services.git_connection_flows.github_app_flow import GithubAppFlow
    from app.services.system_settings import GithubAppCredentials

    credentials = GithubAppCredentials(
        github_app_id="1",
        github_app_slug="cogito-review",
        github_app_private_key="key",
        github_app_webhook_secret="secret",
    )
    with (
        patch.object(
            GithubAppFlow,
            "is_configured",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.services.git_connection_flows.github_app_flow.load_github_app_credentials",
            new=AsyncMock(return_value=credentials),
        ),
        patch(
            "app.services.git_connection_flows.github_app_flow.create_github_app_install_state",
            return_value="signed-state",
        ),
        patch(
            "app.services.git_connection_flows.github_app_flow.store_pending_github_app_install",
            new=AsyncMock(),
        ),
    ):
        response = await admin_client_with_db.get(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/github/install-url",
        )
    assert response.status_code == 200, response.text
    assert "github.com/apps/cogito-review/installations/new" in response.json()["url"]
    assert "state=signed-state" in response.json()["url"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_member_cannot_get_github_app_install_url(
    member_client_with_db: AsyncClient,
) -> None:
    response = await member_client_with_db.get(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/github/install-url",
    )
    assert response.status_code == 403
