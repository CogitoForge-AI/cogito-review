from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.repositories.git_provider_connections import GitProviderConnectionRow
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
        "auth_type": "pat",
        "external_account_id": "",
        "installation_id": None,
        "encrypted_secrets": {"token": "ghp_test"},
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
        "external_repo_id": "",
        "name": "acme/app",
        "git_provider": "github",
        "repo_full_name": "acme/app",
        "llm_provider_id": None,
        "github_webhook_secret": "secret",
        "system_prompt": "",
        "enabled": True,
        "ado_organization": "",
        "ado_project": "",
        "ado_webhook_username": "",
        "ado_webhook_password": "",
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
    from unittest.mock import AsyncMock, patch

    from coreview_shared.git.models import GitConfigValidationResult

    listing = await client.get(f"/api/v1/teams/{DEFAULT_TEAM_ID}/git-connections")
    assert listing.status_code == 200, listing.text
    for item in listing.json()["items"]:
        if item["git_provider"] == "github" and item["status"] == "connected":
            return item["id"]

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
