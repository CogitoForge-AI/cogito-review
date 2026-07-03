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
