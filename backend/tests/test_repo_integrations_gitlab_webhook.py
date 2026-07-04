from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from coreview_shared.git.models import GitConfigValidationResult

from app.schemas.repo_integration import RepoIntegrationCreate
from app.services.gitlab_webhook_provisioning import GitLabWebhookProvisionError
from app.services.repo_integrations import create_repo_integration
from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)


@pytest.mark.asyncio
async def test_create_repo_integration_auto_provisions_gitlab_oauth_webhook() -> None:
    team_id = make_connection_row().team_id
    connection_id = DEFAULT_CONNECTION_ID
    payload = RepoIntegrationCreate(
        connection_id=connection_id,
        name="GitLab Repo",
        git_provider="gitlab",
        repo_full_name="group/project",
    )

    created_row = make_connection_row(
        git_provider="gitlab",
        auth_type="oauth",
        id=connection_id,
    )
    integration_id = uuid4()

    conn = AsyncMock()
    with (
        patch(
            "app.services.repo_integrations.TeamRepository",
        ) as team_repo_cls,
        patch(
            "app.services.repo_integrations.validate_llm_provider_for_org",
            AsyncMock(return_value=None),
        ),
        patch(
            "app.services.repo_integrations.get_git_connection_provider"
        ) as get_provider,
        patch(
            "app.services.repo_integrations.get_active_connection_for_team",
            AsyncMock(return_value=created_row),
        ),
        patch(
            "app.services.git_webhook_strategy.gitlab_oauth_webhook_auto_provision_enabled",
            return_value=True,
        ),
        patch(
            "app.services.repo_integrations.RepoIntegrationRepository",
        ) as repo_repo_cls,
        patch(
            "app.services.repo_integrations.apply_webhook_auto_provision",
            AsyncMock(return_value={"gitlab_webhook_secret": "whsec_generated"}),
        ) as provision_mock,
        patch(
            "app.services.repo_integrations.to_repo_integration_response",
            AsyncMock(return_value=object()),
        ),
    ):
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        repo_repo = repo_repo_cls.return_value
        empty_row = make_repo_integration_row(
            id=integration_id,
            gitlab_webhook_secret="",
        )
        updated_row = make_repo_integration_row(
            id=integration_id,
            gitlab_webhook_secret="whsec_generated",
        )
        repo_repo.create = AsyncMock(return_value=empty_row)
        repo_repo.update = AsyncMock(return_value=updated_row)

        await create_repo_integration(conn, team_id, payload)

    provision_mock.assert_awaited_once()
    repo_repo.update.assert_awaited_once_with(
        integration_id,
        gitlab_webhook_secret="whsec_generated",
    )


@pytest.mark.asyncio
async def test_create_repo_integration_rolls_back_when_gitlab_webhook_fails() -> None:
    team_id = make_connection_row().team_id
    connection_id = DEFAULT_CONNECTION_ID
    payload = RepoIntegrationCreate(
        connection_id=connection_id,
        name="GitLab Repo",
        git_provider="gitlab",
        repo_full_name="group/project",
    )
    connection = make_connection_row(
        git_provider="gitlab",
        auth_type="oauth",
        id=connection_id,
    )
    integration_id = uuid4()

    conn = AsyncMock()
    with (
        patch(
            "app.services.repo_integrations.TeamRepository",
        ) as team_repo_cls,
        patch(
            "app.services.repo_integrations.validate_llm_provider_for_org",
            AsyncMock(return_value=None),
        ),
        patch(
            "app.services.repo_integrations.get_git_connection_provider"
        ) as get_provider,
        patch(
            "app.services.repo_integrations.get_active_connection_for_team",
            AsyncMock(return_value=connection),
        ),
        patch(
            "app.services.git_webhook_strategy.gitlab_oauth_webhook_auto_provision_enabled",
            return_value=True,
        ),
        patch(
            "app.services.repo_integrations.RepoIntegrationRepository",
        ) as repo_repo_cls,
        patch(
            "app.services.repo_integrations.apply_webhook_auto_provision",
            AsyncMock(
                side_effect=GitLabWebhookProvisionError(
                    "Insufficient permissions",
                    error_code="gitlab_insufficient_permissions",
                )
            ),
        ),
        patch(
            "app.services.repo_integrations.delete_repo_integration",
            AsyncMock(return_value=None),
        ) as delete_mock,
    ):
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        repo_repo = repo_repo_cls.return_value
        repo_repo.create = AsyncMock(
            return_value=make_repo_integration_row(
                id=integration_id,
                gitlab_webhook_secret="",
            )
        )

        with pytest.raises(GitLabWebhookProvisionError):
            await create_repo_integration(conn, team_id, payload)

    delete_mock.assert_awaited_once_with(conn, integration_id, skip_hook_cleanup=True)
