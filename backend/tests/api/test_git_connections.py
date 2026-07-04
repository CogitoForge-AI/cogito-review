import uuid
from unittest.mock import AsyncMock, patch

import pytest
from coreview_shared.git.models import GitConfigValidationResult
from httpx import AsyncClient

from app.repositories.teams import DEFAULT_TEAM_ID


@pytest.mark.integration
@pytest.mark.asyncio
async def test_create_and_revoke_git_connection(
    admin_client_with_db: AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    with patch(
        "app.services.git_connections.get_git_connection_provider"
    ) as get_provider:
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        provider.list_repositories = AsyncMock(return_value=([], 0))
        create = await admin_client_with_db.post(
            f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
            json={
                "git_provider": "gitlab",
                "auth_type": "pat",
                "token": f"glpat_{suffix}",
                "instance_url": f"https://gitlab-{suffix}.example.com",
            },
        )
    assert create.status_code == 201, create.text
    connection_id = create.json()["id"]

    listing = await admin_client_with_db.get(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
    )
    assert listing.status_code == 200
    assert any(item["id"] == connection_id for item in listing.json()["items"])

    revoke = await admin_client_with_db.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/{connection_id}/revoke",
    )
    assert revoke.status_code == 200, revoke.text


@pytest.mark.integration
@pytest.mark.asyncio
async def test_member_cannot_create_github_pat_connection(
    member_client_with_db: AsyncClient,
) -> None:
    response = await member_client_with_db.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
        json={
            "git_provider": "github",
            "auth_type": "pat",
            "token": "ghp_test",
            "repo_full_name": "acme-corp/backend-api",
        },
    )
    assert response.status_code == 403
