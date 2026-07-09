from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.services.git_webhook_strategy import plan_webhook_on_create
from app.services.github_webhook_provisioning import (
    GitHubWebhookProvisionError,
    github_oauth_webhook_auto_provision_enabled,
    provision_github_repo_webhook,
)
from tests.helpers.git_connections import make_connection_row


def test_github_oauth_webhook_auto_provision_enabled() -> None:
    oauth = make_connection_row(git_provider="github", auth_type="oauth")
    app = make_connection_row(git_provider="github", auth_type="app")
    assert github_oauth_webhook_auto_provision_enabled(oauth) is True
    assert github_oauth_webhook_auto_provision_enabled(app) is False


def test_plan_webhook_on_create_github_oauth_auto_provision() -> None:
    connection = make_connection_row(git_provider="github", auth_type="oauth")
    plan = plan_webhook_on_create(
        git_provider="github",
        credential_method="connection",
        connection=connection,
        repo_full_name="acme/repo",
    )
    assert plan.auto_provision is True


def test_plan_webhook_on_create_github_oauth_requires_repo_full_name() -> None:
    connection = make_connection_row(git_provider="github", auth_type="oauth")
    with pytest.raises(ValueError, match="Repository path is required"):
        plan_webhook_on_create(
            git_provider="github",
            credential_method="connection",
            connection=connection,
            repo_full_name="",
        )


@pytest.mark.asyncio
async def test_provision_github_repo_webhook_creates_hook() -> None:
    connection = make_connection_row(git_provider="github", auth_type="oauth")
    integration_id = uuid4()
    list_response = MagicMock()
    list_response.status_code = 200
    list_response.json.return_value = []
    create_response = MagicMock()
    create_response.status_code = 201

    with (
        patch(
            "app.services.github_webhook_provisioning.get_github_oauth_access_token",
            AsyncMock(return_value="gho_token"),
        ),
        patch(
            "app.services.github_webhook_provisioning.ensure_organization_settings",
            AsyncMock(return_value=MagicMock()),
        ),
        patch(
            "app.services.github_webhook_provisioning.gitlab_webhook_base_url",
            return_value="https://api.example.com",
        ),
        patch(
            "app.services.github_webhook_provisioning.is_webhook_url_unreachable_from_gitlab_saas",
            return_value=False,
        ),
        patch(
            "app.services.github_webhook_provisioning.httpx.AsyncClient",
        ) as mock_client_cls,
    ):
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get.return_value = list_response
        mock_client.post.return_value = create_response
        mock_client_cls.return_value = mock_client

        secret = await provision_github_repo_webhook(
            AsyncMock(),
            connection=connection,
            repo_full_name="acme/repo",
            integration_id=integration_id,
        )

    assert secret
    mock_client.post.assert_awaited_once()
    payload = mock_client.post.await_args.kwargs["json"]
    assert payload["events"] == [
        "pull_request",
        "pull_request_review_comment",
    ]


@pytest.mark.asyncio
async def test_provision_github_repo_webhook_maps_forbidden() -> None:
    connection = make_connection_row(git_provider="github", auth_type="oauth")
    list_response = MagicMock()
    list_response.status_code = 200
    list_response.json.return_value = []
    create_response = MagicMock()
    create_response.status_code = 403
    create_response.json.return_value = {"message": "Forbidden"}

    with (
        patch(
            "app.services.github_webhook_provisioning.get_github_oauth_access_token",
            AsyncMock(return_value="gho_token"),
        ),
        patch(
            "app.services.github_webhook_provisioning.ensure_organization_settings",
            AsyncMock(return_value=MagicMock()),
        ),
        patch(
            "app.services.github_webhook_provisioning.gitlab_webhook_base_url",
            return_value="https://api.example.com",
        ),
        patch(
            "app.services.github_webhook_provisioning.is_webhook_url_unreachable_from_gitlab_saas",
            return_value=False,
        ),
        patch(
            "app.services.github_webhook_provisioning.httpx.AsyncClient",
        ) as mock_client_cls,
    ):
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.get.return_value = list_response
        mock_client.post.return_value = create_response
        mock_client_cls.return_value = mock_client

        with pytest.raises(
            GitHubWebhookProvisionError,
            match="Insufficient GitHub permissions",
        ):
            await provision_github_repo_webhook(
                AsyncMock(),
                connection=connection,
                repo_full_name="acme/repo",
                integration_id=uuid4(),
            )
