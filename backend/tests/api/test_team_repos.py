import uuid
from unittest.mock import AsyncMock, patch

import pytest
from coreview_shared.git.models import GitConfigValidationResult
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import get_current_user
from app.main import create_app
from app.repositories.teams import DEFAULT_TEAM_ID
from tests.conftest import make_dev_user


@pytest.fixture
async def client_with_db() -> AsyncClient:
    app = create_app()
    dev_user = make_dev_user()

    async def override_get_current_user():
        return dev_user

    app.dependency_overrides[get_current_user] = override_get_current_user
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    app.dependency_overrides.clear()


async def _create_git_connection(client: AsyncClient, suffix: str) -> str:
    with patch(
        "app.services.git_connections.get_git_connection_provider"
    ) as get_provider:
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        provider.list_repositories = AsyncMock(return_value=([], 0))
        response = await client.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
            json={
                "git_provider": "github",
                "auth_type": "pat",
                "token": f"ghp_{suffix}",
            },
        )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_update_repo_integration(client_with_db: AsyncClient) -> None:
    suffix = uuid.uuid4().hex[:8]
    connection_id = await _create_git_connection(client_with_db, suffix)
    with patch(
        "app.services.repo_integrations.validate_git_credentials_for_integration",
        new=AsyncMock(
            return_value=GitConfigValidationResult(
                ok=True, message="Connection successful."
            )
        ),
    ):
        create = await client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/repos",
            json={
                "connection_id": connection_id,
                "name": f"Test Repo {suffix}",
                "git_provider": "github",
                "repo_full_name": f"acme/test-repo-{suffix}",
                "github_webhook_secret": "whsec-test",
                "ado_webhook_username": "hook-user",
                "ado_webhook_password": "hook-pass",
                "system_prompt": "Review carefully.",
                "enabled": True,
            },
        )
    assert create.status_code == 201, create.text
    integration_id = create.json()["id"]

    update = await client_with_db.put(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/repos/{integration_id}",
        json={
            "name": f"Test Repo Renamed {suffix}",
            "system_prompt": "Updated prompt.",
            "ado_webhook_username": "hook-user-updated",
        },
    )
    assert update.status_code == 200, update.text
    body = update.json()
    assert body["name"] == f"Test Repo Renamed {suffix}"
    assert body["system_prompt"] == "Updated prompt."

    delete = await client_with_db.delete(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/repos/{integration_id}",
    )
    assert delete.status_code == 204


@pytest.mark.integration
@pytest.mark.asyncio
async def test_create_repo_integration_rejects_invalid_credentials(
    client_with_db: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    connection_id = await _create_git_connection(client_with_db, suffix)
    with patch(
        "app.services.repo_integrations.validate_git_credentials_for_integration",
        new=AsyncMock(
            side_effect=__import__(
                "app.services.git_credential_validation",
                fromlist=["GitCredentialValidationError"],
            ).GitCredentialValidationError(
                GitConfigValidationResult(
                    ok=False,
                    error_code="token_expired",
                    message="GitHub token is expired or invalid.",
                    details={"provider": "github"},
                )
            )
        ),
    ):
        response = await client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/repos",
            json={
                "connection_id": connection_id,
                "name": f"Bad Repo {suffix}",
                "git_provider": "github",
                "repo_full_name": f"acme/bad-{suffix}",
                "github_webhook_secret": "whsec-test",
            },
        )
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["detail"]["error_code"] == "token_expired"
    assert "expired" in body["detail"]["message"].lower()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_validate_repo_credentials_endpoint(client_with_db: AsyncClient) -> None:
    suffix = uuid.uuid4().hex[:8]
    connection_id = await _create_git_connection(client_with_db, suffix)
    with patch(
        "app.api.v1.team_repos.validate_repo_integration_payload",
        new=AsyncMock(
            return_value=GitConfigValidationResult(
                ok=True,
                message="Connection successful.",
                details={"provider": "github"},
            )
        ),
    ):
        response = await client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/repos/validate-credentials",
            json={
                "connection_id": connection_id,
                "repo_full_name": "acme/app",
            },
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["message"] == "Connection successful."
