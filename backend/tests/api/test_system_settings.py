from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.dependencies import AuthContext, get_auth_context, get_current_user
from app.dependencies import get_conn
from app.main import create_app
from app.schemas.system_settings import SystemSettingsResponse
from tests.conftest import make_dev_user, make_effective_permissions


def _sample_response(**overrides: object) -> SystemSettingsResponse:
    from datetime import UTC, datetime

    payload = {
        "general": {
            "organization_name": "Acme",
            "frontend_url": "https://app.example.com",
            "public_api_url": "https://api.example.com",
            "session_ttl_seconds": 3600,
        },
        "review": {
            "review_timeout_seconds": 600,
            "opencode_agent": "code-reviewer",
            "opencode_log_level": "INFO",
            "default_system_prompt": "",
            "stale_review_grace_seconds": 120,
        },
        "analytics": {
            "analytics_rolling_days": 7,
            "analytics_low_sample_threshold": 5,
            "analytics_backfill_days": 30,
            "analytics_rollup_interval_seconds": 86400,
            "usage_rollup_window_days": 30,
            "usage_rollup_interval_seconds": 86400,
        },
        "runtime_limits": {
            "agent_mem_limit": "1g",
            "agent_cpus": 1.0,
            "worker_concurrency": 1,
            "agent_image": "agent:latest",
        },
        "application": {
            "cors_origins": ["https://app.example.com"],
            "recent_review_limit": 5,
        },
        "github_app": {
            "configured": False,
            "github_app_id": "",
            "github_app_slug": "",
            "private_key_configured": False,
            "webhook_secret_configured": False,
        },
        "infrastructure": {
            "runtime_provider": "docker",
            "workspace_root": "/workspaces",
            "docker_host": "",
            "agent_network": "cogito-review",
            "k8s_namespace": "",
            "k8s_run_namespace": "",
            "k8s_installation_ref": "",
            "k8s_runtime_policy_ref": "",
            "k8s_scaling_policy_ref": "",
            "auth_enabled": True,
            "bootstrap_org_admin_email": "",
            "metrics_enabled": True,
            "metrics_bind_host": "0.0.0.0",
            "metrics_bind_port": 9090,
            "static_dir": "",
            "app_version": "dev",
        },
        "updated_at": datetime.now(tz=UTC),
    }
    payload.update(overrides)
    return SystemSettingsResponse.model_validate(payload)


@pytest.fixture
async def app_client():
    app = create_app()
    mock_conn = AsyncMock()

    async def override_get_conn():
        yield mock_conn

    app.dependency_overrides[get_conn] = override_get_conn
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield app, client, mock_conn
    app.dependency_overrides.clear()


def _set_auth(app, *, user, auth_enabled: bool = True) -> None:
    permissions = make_effective_permissions(user, [])

    async def override_auth_context():
        return AuthContext(
            user=user,
            accessible_team_ids=[],
            auth_enabled=auth_enabled,
            permissions=permissions,
        )

    async def override_current_user():
        return user

    app.dependency_overrides[get_auth_context] = override_auth_context
    app.dependency_overrides[get_current_user] = override_current_user


async def _mock_require_permission(user, conn, action, *, team_id=None):
    if user.is_org_admin:
        return user
    from fastapi import HTTPException

    raise HTTPException(status_code=403, detail="Permission denied")


@pytest.mark.asyncio
async def test_get_system_settings_requires_permission(app_client) -> None:
    app, client, _mock_conn = app_client
    member = make_dev_user(is_org_admin=False)
    _set_auth(app, user=member)

    response = await client.get("/api/v1/settings/system")

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_system_settings_returns_payload(app_client) -> None:
    app, client, _mock_conn = app_client
    admin = make_dev_user(is_org_admin=True)
    _set_auth(app, user=admin)

    with patch(
        "app.auth.dependencies.require_permission",
        side_effect=_mock_require_permission,
    ):
        with patch(
            "app.api.v1.system_settings.get_system_settings_response",
            new=AsyncMock(return_value=_sample_response()),
        ):
            response = await client.get("/api/v1/settings/system")

    assert response.status_code == 200
    assert response.json()["general"]["organization_name"] == "Acme"


@pytest.mark.asyncio
async def test_put_system_settings_updates(app_client) -> None:
    app, client, _mock_conn = app_client
    admin = make_dev_user(is_org_admin=True)
    _set_auth(app, user=admin)

    with patch(
        "app.auth.dependencies.require_permission",
        side_effect=_mock_require_permission,
    ):
        with patch(
            "app.api.v1.system_settings.update_system_settings",
            new=AsyncMock(
                return_value=_sample_response(
                    general={
                        "organization_name": "New",
                        "frontend_url": "https://app.example.com",
                        "public_api_url": "https://api.example.com",
                        "session_ttl_seconds": 3600,
                    }
                )
            ),
        ) as update:
            response = await client.put(
                "/api/v1/settings/system",
                json={"general": {"organization_name": "New"}},
            )

    assert response.status_code == 200
    update.assert_awaited_once()


@pytest.mark.asyncio
async def test_put_github_app_settings_requires_admin(app_client) -> None:
    app, client, _mock_conn = app_client
    member = make_dev_user(is_org_admin=False)
    _set_auth(app, user=member)

    response = await client.put(
        "/api/v1/settings/system/github-app",
        json={"github_app_id": "1", "github_app_slug": "app"},
    )

    assert response.status_code == 403
