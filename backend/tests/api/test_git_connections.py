import uuid
from collections.abc import AsyncIterator

import asyncpg
import pytest
from httpx import AsyncClient

from app.config import get_settings
from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.teams import DEFAULT_TEAM_ID


@pytest.fixture
async def admin_client_with_seeded_gitlab_oauth(
    admin_client_with_db: AsyncClient,
) -> AsyncIterator[tuple[AsyncClient, str]]:
    suffix = uuid.uuid4().hex[:8]
    instance_url = f"https://gitlab-{suffix}.example.com"
    pool = await asyncpg.create_pool(get_settings().database_url)
    try:
        async with pool.acquire() as conn:
            repo = GitProviderConnectionRepository(conn)
            await repo.revoke_active_for_team_provider(
                team_id=DEFAULT_TEAM_ID,
                git_provider="gitlab",
                instance_url=instance_url,
                auth_type="oauth",
            )
            row = await repo.create(
                team_id=DEFAULT_TEAM_ID,
                git_provider="gitlab",
                instance_url=instance_url,
                auth_type="oauth",
                secrets={
                    "client_id": "client-id",
                    "client_secret": "client-secret",
                    "access_token": "access-token",
                    "refresh_token": "refresh-token",
                    "expires_at": "9999999999",
                },
                external_account_id="test-user",
            )
            connection_id = str(row.id)
    finally:
        await pool.close()
    yield admin_client_with_db, connection_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_list_and_revoke_git_connection(
    admin_client_with_seeded_gitlab_oauth: tuple[AsyncClient, str],
) -> None:
    client, connection_id = admin_client_with_seeded_gitlab_oauth

    listing = await client.get(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections",
    )
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert any(item["id"] == connection_id for item in items)

    revoke = await client.post(
        f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections/{connection_id}/revoke",
    )
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["linked_repo_count"] == 0


@pytest.mark.integration
@pytest.mark.asyncio
async def test_git_provider_capabilities_endpoint(
    admin_client_with_db: AsyncClient,
) -> None:
    response = await admin_client_with_db.get("/api/v1/git-providers/capabilities")
    assert response.status_code == 200, response.text
    data = response.json()
    assert "items" in data
    assert len(data["items"]) > 0
