from unittest.mock import AsyncMock, patch

import pytest
from coreview_shared.git.models import GitConfigValidationResult
from httpx import AsyncClient

from app.repositories.teams import DEFAULT_TEAM_ID


@pytest.mark.integration
@pytest.mark.asyncio
async def test_create_github_pat_connection(
    admin_client_with_db: AsyncClient,
) -> None:
    listing = await admin_client_with_db.get(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
    )
    assert listing.status_code == 200, listing.text
    for item in listing.json().get("items", []):
        if (
            item["git_provider"] == "github"
            and item["status"] == "connected"
            and item["auth_type"] == "pat"
        ):
            revoke = await admin_client_with_db.post(
                f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/{item['id']}/revoke",
            )
            assert revoke.status_code == 200, revoke.text

    with patch(
        "app.services.git_connections.get_git_connection_provider"
    ) as get_provider:
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        response = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
            json={
                "git_provider": "github",
                "auth_type": "pat",
                "token": "ghp_test",
                "repo_full_name": "acme-corp/backend-api",
            },
        )
    assert response.status_code == 201, response.text
    assert response.json()["auth_type"] == "pat"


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
    with patch(
        "app.services.git_connections.github_app_configured", return_value=False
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
    with patch("app.services.git_connections.github_app_configured", return_value=True):
        with patch(
            "app.services.git_connections.get_code_review_settings",
        ) as get_settings:
            settings = get_settings.return_value
            settings.github_app_slug = "cogito-review"
            with patch(
                "app.services.git_connections.create_github_app_install_state",
                return_value="signed-state",
            ):
                with patch(
                    "app.services.git_connections.store_pending_github_app_install",
                    new=AsyncMock(),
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
