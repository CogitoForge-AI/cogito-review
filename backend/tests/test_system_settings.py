from uuid import UUID

from app.services.system_settings import (
    OrganizationSettingsRowProxy,
    resolve_combined_system_prompt,
)


def test_resolve_combined_system_prompt_merges_org_and_repo() -> None:
    assert (
        resolve_combined_system_prompt("Org instructions", "Repo override")
        == "Org instructions\n\nRepo override"
    )


def test_resolve_combined_system_prompt_omits_empty_layers() -> None:
    assert resolve_combined_system_prompt("", "Repo only") == "Repo only"
    assert resolve_combined_system_prompt("Org only", "") == "Org only"
    assert resolve_combined_system_prompt("", "") == ""


def test_organization_settings_row_proxy_fields() -> None:
    row = OrganizationSettingsRowProxy(
        organization_id=UUID("00000000-0000-4000-8000-000000000001"),
        organization_name="Acme",
        review_timeout_seconds=900,
        opencode_agent="code-reviewer",
        opencode_log_level="DEBUG",
        default_system_prompt="",
        stale_review_grace_seconds=120,
        analytics_rolling_days=7,
        analytics_low_sample_threshold=5,
        analytics_backfill_days=30,
        analytics_rollup_interval_seconds=86400,
        usage_rollup_window_days=30,
        usage_rollup_interval_seconds=86400,
        session_ttl_seconds=3600,
        frontend_url="https://app.example.com",
        public_api_url="https://api.example.com",
        agent_mem_limit="2g",
        agent_cpus=2.0,
        worker_concurrency=2,
        agent_image="agent:latest",
        cors_origins=["https://app.example.com"],
        recent_review_limit=10,
    )
    assert row.review_timeout_seconds == 900
    assert row.agent_image == "agent:latest"
