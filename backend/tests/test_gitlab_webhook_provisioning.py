from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from app.config import CodeReviewSettings
from app.services.gitlab_webhook_provisioning import (
    GitLabWebhookProvisionError,
    _map_gitlab_hook_error,
    build_gitlab_integration_webhook_url,
    generate_gitlab_signing_token,
    gitlab_oauth_webhook_auto_provision_enabled,
    provision_gitlab_project_webhook,
)
from app.services.public_urls import (
    gitlab_webhook_base_url,
    is_webhook_url_unreachable_from_gitlab_saas,
)
from tests.helpers.git_connections import make_connection_row


def test_gitlab_oauth_webhook_auto_provision_enabled() -> None:
    oauth_connection = make_connection_row(git_provider="gitlab", auth_type="oauth")
    pat_connection = make_connection_row(git_provider="gitlab", auth_type="pat")
    assert gitlab_oauth_webhook_auto_provision_enabled(oauth_connection) is True
    assert gitlab_oauth_webhook_auto_provision_enabled(pat_connection) is False


@pytest.mark.parametrize(
    ("agent_callback_url", "expected_host"),
    [
        ("http://api:8000/api/v1/agent/review-events", "api"),
        ("http://localhost:8000/api/v1/agent/review-events", "localhost"),
    ],
)
def test_gitlab_webhook_base_url_keeps_internal_hostname(
    agent_callback_url: str,
    expected_host: str,
) -> None:
    settings = CodeReviewSettings(
        agent_callback_url=agent_callback_url,
        public_api_url="",
    )
    with patch(
        "app.services.public_urls.get_code_review_settings",
        return_value=settings,
    ):
        url = gitlab_webhook_base_url()
    assert expected_host in url


def test_is_webhook_url_unreachable_from_gitlab_saas() -> None:
    assert is_webhook_url_unreachable_from_gitlab_saas("http://localhost:8000/hook")
    assert is_webhook_url_unreachable_from_gitlab_saas("http://api:8000/hook")
    assert not is_webhook_url_unreachable_from_gitlab_saas(
        "https://review.example.com/hook"
    )


def test_build_gitlab_integration_webhook_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration_id = uuid4()
    monkeypatch.setattr(
        "app.services.gitlab_webhook_provisioning.gitlab_webhook_base_url",
        lambda: "https://review.example.com",
    )
    url = build_gitlab_integration_webhook_url(integration_id)
    assert url == f"https://review.example.com/api/v1/webhooks/gitlab/{integration_id}"


def test_generate_gitlab_signing_token_format() -> None:
    token = generate_gitlab_signing_token()
    assert token.startswith("whsec_")


def test_map_gitlab_hook_error_invalid_url() -> None:
    response = httpx.Response(
        422,
        json={"message": "Invalid url given"},
        request=httpx.Request("POST", "https://gitlab.com/api/v4/projects/x/hooks"),
    )
    error = _map_gitlab_hook_error(response, repo_full_name="group/project")
    assert error.error_code == "gitlab_webhook_url_unreachable"
    assert "COGITO_REVIEW_PUBLIC_API_URL" in error.message


@pytest.mark.asyncio
async def test_provision_gitlab_webhook_rejects_localhost_on_gitlab_com() -> None:
    connection = make_connection_row(git_provider="gitlab", auth_type="oauth")
    integration_id = uuid4()
    with (
        patch(
            "app.services.gitlab_webhook_provisioning.get_gitlab_oauth_access_token",
            return_value="oauth-token",
        ),
        patch(
            "app.services.gitlab_webhook_provisioning.build_gitlab_integration_webhook_url",
            return_value="http://localhost:8000/api/v1/webhooks/gitlab/x",
        ),
        pytest.raises(GitLabWebhookProvisionError) as exc_info,
    ):
        await provision_gitlab_project_webhook(
            None,
            connection=connection,
            instance_url="",
            repo_full_name="group/project",
            integration_id=integration_id,
        )
    assert exc_info.value.error_code == "gitlab_webhook_url_unreachable"


@pytest.mark.asyncio
async def test_provision_gitlab_project_webhook_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import AsyncMock, patch

    connection = make_connection_row(git_provider="gitlab", auth_type="oauth")
    integration_id = uuid4()
    mock_response = httpx.Response(
        201,
        json={"id": 1},
        request=httpx.Request("POST", "https://gitlab.com/api/v4/projects/x/hooks"),
    )
    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch(
            "app.services.gitlab_webhook_provisioning.get_gitlab_oauth_access_token",
            AsyncMock(return_value="oauth-token"),
        ),
        patch(
            "app.services.gitlab_webhook_provisioning.build_gitlab_integration_webhook_url",
            return_value="https://review.example.com/api/v1/webhooks/gitlab/x",
        ),
        patch(
            "app.services.gitlab_webhook_provisioning.httpx.AsyncClient",
            return_value=mock_client,
        ),
    ):
        secret = await provision_gitlab_project_webhook(
            None,
            connection=connection,
            instance_url="",
            repo_full_name="group/project",
            integration_id=integration_id,
        )

    assert secret.startswith("whsec_")
