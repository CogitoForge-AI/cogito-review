import hashlib
import hmac
import json
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.responses import JSONResponse
from httpx import AsyncClient

from app.services.system_settings import GithubAppCredentials
from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)
from tests.helpers.org_settings import sample_org_settings


def _sign_github_payload(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _github_credentials(*, webhook_secret: str = "whsec_test") -> GithubAppCredentials:
    return GithubAppCredentials(
        github_app_id="1",
        github_app_slug="test-app",
        github_app_private_key="key",
        github_app_webhook_secret=webhook_secret,
    )


@contextmanager
def _github_webhook_patches(
    *,
    webhook_secret: str = "whsec_test",
    review_timeout_seconds: int = 600,
) -> Iterator[None]:
    with (
        patch(
            "app.api.v1.webhooks.load_github_app_credentials",
            new=AsyncMock(
                return_value=_github_credentials(webhook_secret=webhook_secret),
            ),
        ),
        patch(
            "app.api.v1.webhooks.ensure_organization_settings",
            new=AsyncMock(
                return_value=sample_org_settings(
                    review_timeout_seconds=review_timeout_seconds,
                )
            ),
        ),
    ):
        yield


@pytest.mark.integration
@pytest.mark.asyncio
async def test_github_app_webhook_rejects_invalid_signature(
    admin_client_with_db: AsyncClient,
) -> None:
    body = json.dumps({"action": "opened"}).encode()
    with _github_webhook_patches():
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
    with _github_webhook_patches(webhook_secret=secret):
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
    with _github_webhook_patches(webhook_secret=secret):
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
    with _github_webhook_patches(webhook_secret=secret):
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
