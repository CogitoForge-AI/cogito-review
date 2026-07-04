from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch
from uuid import UUID

from app.services.system_settings import OrganizationSettingsRowProxy


def sample_org_settings(**overrides: object) -> OrganizationSettingsRowProxy:
    defaults: dict[str, object] = {
        "organization_id": UUID("00000000-0000-4000-8000-000000000001"),
        "organization_name": "Default Organization",
        "review_timeout_seconds": 600,
        "opencode_agent": "code-reviewer",
        "opencode_log_level": "INFO",
        "default_system_prompt": "",
        "stale_review_grace_seconds": 120,
        "analytics_rolling_days": 7,
        "analytics_low_sample_threshold": 5,
        "analytics_backfill_days": 30,
        "analytics_rollup_interval_seconds": 86400,
        "usage_rollup_window_days": 30,
        "usage_rollup_interval_seconds": 86400,
        "session_ttl_seconds": 86400,
        "frontend_url": "http://localhost:5173",
        "public_api_url": "",
        "agent_mem_limit": "1g",
        "agent_cpus": 1.0,
        "worker_concurrency": 1,
        "agent_image": "cogito-review-agent:dev",
        "cors_origins": ["http://localhost:5173"],
        "recent_review_limit": 5,
    }
    defaults.update(overrides)
    return OrganizationSettingsRowProxy(**defaults)  # type: ignore[arg-type]


@contextmanager
def patch_ensure_org_settings(
    module: str,
    **overrides: object,
) -> Iterator[OrganizationSettingsRowProxy]:
    org = sample_org_settings(**overrides)
    with patch(
        f"{module}.ensure_organization_settings",
        new=AsyncMock(return_value=org),
    ):
        yield org
