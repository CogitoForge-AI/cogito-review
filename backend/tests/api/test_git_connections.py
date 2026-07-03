import uuid
from unittest.mock import AsyncMock, patch

import pytest
from coreview_shared.git.models import GitConfigValidationResult
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import get_current_user
from app.main import create_app
from app.rbac.catalog import ActionKey
from app.repositories.teams import DEFAULT_TEAM_ID
from tests.conftest import make_dev_user, make_effective_permissions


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


@pytest.mark.integration
@pytest.mark.asyncio
async def test_create_and_revoke_git_connection(client_with_db: AsyncClient) -> None:
    suffix = uuid.uuid4().hex[:8]
    with patch(
        "app.services.git_connections.get_git_connection_provider"
    ) as get_provider:
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        provider.list_repositories = AsyncMock(return_value=([], 0))
        create = await client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
            json={
                "git_provider": "github",
                "auth_type": "pat",
                "token": f"ghp_{suffix}",
            },
        )
    assert create.status_code == 201, create.text
    connection_id = create.json()["id"]

    listing = await client_with_db.get(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
    )
    assert listing.status_code == 200
    assert any(item["id"] == connection_id for item in listing.json()["items"])

    revoke = await client_with_db.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/{connection_id}/revoke",
    )
    assert revoke.status_code == 200, revoke.text


@pytest.mark.integration
@pytest.mark.asyncio
async def test_member_cannot_create_git_connection(client_with_db: AsyncClient) -> None:
    from app.auth import dependencies as auth_dependencies

    member_user = make_dev_user(is_org_admin=False, email="member@example.com")
    permissions = make_effective_permissions(
        member_user,
        [DEFAULT_TEAM_ID],
        team_role="member",
    )
    member_actions = permissions.team_actions[str(DEFAULT_TEAM_ID)]
    assert ActionKey.GIT_CONNECTION_MANAGE.value not in member_actions

    async def override_get_current_user():
        return member_user

    async def override_get_effective_permissions():
        return permissions

    app = create_app()
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[auth_dependencies.get_effective_permissions] = (
        override_get_effective_permissions
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
                json={
                    "git_provider": "github",
                    "auth_type": "pat",
                    "token": "ghp_test",
                },
            )
            assert response.status_code == 403
