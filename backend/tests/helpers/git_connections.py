from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg

from app.config import get_settings
from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)
from app.repositories.repo_integrations import RepoIntegrationRow
from app.repositories.teams import DEFAULT_TEAM_ID

DEFAULT_CONNECTION_ID = UUID("22222222-2222-2222-2222-222222222222")


def make_connection_row(**overrides: object) -> GitProviderConnectionRow:
    now = datetime.now(tz=UTC)
    defaults: dict[str, object] = {
        "id": DEFAULT_CONNECTION_ID,
        "team_id": DEFAULT_TEAM_ID,
        "git_provider": "github",
        "instance_url": "",
        "auth_type": "app",
        "external_account_id": "acme-corp",
        "installation_id": 12345,
        "encrypted_secrets": {},
        "connected_by_user_id": None,
        "connected_at": now,
        "revoked_at": None,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return GitProviderConnectionRow(**defaults)  # type: ignore[arg-type]


def make_repo_integration_row(**overrides: object) -> RepoIntegrationRow:
    now = datetime.now(tz=UTC)
    defaults: dict[str, object] = {
        "id": uuid4(),
        "team_id": DEFAULT_TEAM_ID,
        "connection_id": DEFAULT_CONNECTION_ID,
        "credential_method": "connection",
        "encrypted_token": {},
        "external_repo_id": "1",
        "name": "acme/app",
        "git_provider": "github",
        "repo_full_name": "acme/app",
        "llm_provider_id": None,
        "github_webhook_secret": "",
        "system_prompt": "",
        "enabled": True,
        "ado_organization": "",
        "ado_project": "",
        "ado_webhook_username": "",
        "ado_webhook_password": "",
        "ado_service_hook_ids": [],
        "gitlab_base_url": "",
        "gitlab_webhook_secret": "",
        "bitbucket_webhook_secret": "",
        "bitbucket_dc_base_url": "",
        "bitbucket_dc_webhook_username": "",
        "bitbucket_dc_webhook_password": "",
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return RepoIntegrationRow(**defaults)  # type: ignore[arg-type]


async def get_or_create_github_connection(client, suffix: str) -> str:
    listing = await client.get(f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections")
    assert listing.status_code == 200, listing.text
    for item in listing.json()["items"]:
        if item["git_provider"] == "github" and item["status"] == "connected":
            return item["id"]

    installation_id = int(suffix[:8], 16) % 900000 + 100000
    pool = await asyncpg.create_pool(get_settings().database_url)
    try:
        async with pool.acquire() as conn:
            repo = GitProviderConnectionRepository(conn)
            await repo.revoke_active_for_team_provider(
                team_id=DEFAULT_TEAM_ID,
                git_provider="github",
                instance_url="",
                auth_type="app",
            )
            row = await repo.create(
                team_id=DEFAULT_TEAM_ID,
                git_provider="github",
                instance_url="",
                auth_type="app",
                secrets={},
                external_account_id="acme-corp",
                installation_id=installation_id,
            )
            return str(row.id)
    finally:
        await pool.close()
