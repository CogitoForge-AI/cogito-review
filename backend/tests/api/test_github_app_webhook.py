import hashlib
import hmac
import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.responses import JSONResponse
from httpx import AsyncClient

from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)


def _sign_github_payload(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_webhook_rejects_invalid_signature(
    admin_client_with_db: AsyncClient,
) -> None:
    body = json.dumps({"action": "opened"}).encode()
    with patch(
        "app.api.v1.webhooks.get_code_review_settings",
    ) as get_settings:
        get_settings.return_value.github_app_webhook_secret = "whsec_test"
        response = await admin_client_with_db.post(
            "/api/v1/webhooks/github/app",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-Hub-Signature-256": "sha256=invalid",
            },
        )
    assert response.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_webhook_ignores_unknown_installation(
    admin_client_with_db: AsyncClient,
) -> None:
    payload = {
        "action": "opened",
        "installation": {"id": 999999},
        "repository": {"full_name": "acme/app"},
        "pull_request": {
            "number": 1,
            "head": {"sha": "abc123"},
            "html_url": "https://github.com/acme/app/pull/1",
            "title": "Test",
        },
    }
    body = json.dumps(payload).encode()
    secret = "whsec_test"
    with patch(
        "app.api.v1.webhooks.get_code_review_settings",
    ) as get_settings:
        get_settings.return_value.github_app_webhook_secret = secret
        response = await admin_client_with_db.post(
            "/api/v1/webhooks/github/app",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-Hub-Signature-256": _sign_github_payload(body, secret),
            },
        )
    assert response.status_code == 202, response.text
    assert "no GitHub App connection" in response.json()["detail"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_webhook_routes_to_integration(
    admin_client_with_db: AsyncClient,
) -> None:
    integration_id = uuid4()
    payload = {
        "action": "opened",
        "installation": {"id": 12345},
        "repository": {"full_name": "acme/app"},
        "pull_request": {
            "number": 1,
            "head": {"sha": "abc123"},
            "html_url": "https://github.com/acme/app/pull/1",
            "title": "Test",
        },
    }
    body = json.dumps(payload).encode()
    secret = "whsec_test"
    connection = make_connection_row(
        id=DEFAULT_CONNECTION_ID,
        auth_type="app",
        installation_id=12345,
        encrypted_secrets={},
    )
    integration = make_repo_integration_row(
        id=integration_id,
        connection_id=DEFAULT_CONNECTION_ID,
        repo_full_name="acme/app",
    )
    with patch(
        "app.api.v1.webhooks.get_code_review_settings",
    ) as get_settings:
        get_settings.return_value.github_app_webhook_secret = secret
        get_settings.return_value.review_timeout_seconds = 600
        with patch(
            "app.repositories.git_provider_connections.GitProviderConnectionRepository.get_active_by_installation_id",
            new=AsyncMock(return_value=connection),
        ):
            with patch(
                "app.repositories.repo_integrations.RepoIntegrationRepository.resolve_for_github_app_connection",
                new=AsyncMock(return_value=integration),
            ):
                with patch(
                    "app.api.v1.webhooks._enqueue_webhook_review",
                    new=AsyncMock(return_value={"id": str(uuid4())}),
                ) as enqueue:
                    response = await admin_client_with_db.post(
                        "/api/v1/webhooks/github/app",
                        content=body,
                        headers={
                            "Content-Type": "application/json",
                            "X-GitHub-Event": "pull_request",
                            "X-Hub-Signature-256": _sign_github_payload(body, secret),
                        },
                    )
    assert response.status_code == 202, response.text
    enqueue.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_webhook_routes_review_comment_for_analytics(
    admin_client_with_db: AsyncClient,
) -> None:
    integration_id = uuid4()
    payload = {
        "action": "created",
        "installation": {"id": 12345},
        "repository": {"full_name": "acme/app"},
        "pull_request": {"number": 1},
        "comment": {
            "id": 999,
            "in_reply_to_id": 111,
            "body": "Helpful",
            "created_at": "2026-07-04T00:00:00Z",
        },
        "sender": {"login": "dev", "type": "User"},
    }
    body = json.dumps(payload).encode()
    secret = "whsec_test"
    connection = make_connection_row(
        id=DEFAULT_CONNECTION_ID,
        auth_type="app",
        installation_id=12345,
        encrypted_secrets={},
    )
    integration = make_repo_integration_row(
        id=integration_id,
        connection_id=DEFAULT_CONNECTION_ID,
        repo_full_name="acme/app",
    )
    with patch(
        "app.api.v1.webhooks.get_code_review_settings",
    ) as get_settings:
        get_settings.return_value.github_app_webhook_secret = secret
        get_settings.return_value.review_timeout_seconds = 600
        with patch(
            "app.repositories.git_provider_connections.GitProviderConnectionRepository.get_active_by_installation_id",
            new=AsyncMock(return_value=connection),
        ):
            with patch(
                "app.repositories.repo_integrations.RepoIntegrationRepository.resolve_for_github_app_connection",
                new=AsyncMock(return_value=integration),
            ):
                with patch(
                    "app.api.v1.webhooks._enqueue_webhook_review",
                    new=AsyncMock(
                        return_value=JSONResponse(
                            status_code=202,
                            content={"detail": "analytics event recorded"},
                        )
                    ),
                ) as enqueue:
                    response = await admin_client_with_db.post(
                        "/api/v1/webhooks/github/app",
                        content=body,
                        headers={
                            "Content-Type": "application/json",
                            "X-GitHub-Event": "pull_request_review_comment",
                            "X-GitHub-Delivery": "delivery-review-comment",
                            "X-Hub-Signature-256": _sign_github_payload(body, secret),
                        },
                    )
    assert response.status_code == 202, response.text
    enqueue.assert_awaited_once()
