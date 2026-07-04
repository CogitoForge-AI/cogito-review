import pytest

from app.config import CodeReviewSettings
from app.services.git_credentials import ResolvedGitCredentials
from app.services.review_job_prepare import build_agent_environment
from app.services.system_settings import OrganizationSettingsRowProxy
from tests.conftest import make_review_row
from tests.helpers.git_connections import make_repo_integration_row


def _infra(**overrides: object) -> CodeReviewSettings:
    defaults = {
        "agent_callback_url": "http://callback.example/hook",
        "agent_callback_secret": "callback-secret",
        "workspace_root": "/workspaces",
    }
    defaults.update(overrides)
    return CodeReviewSettings(**defaults)  # type: ignore[arg-type]


def _org_settings(**overrides: object) -> OrganizationSettingsRowProxy:
    from uuid import UUID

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


class _LlmProvider:
    provider_id = "openai-compat"
    base_url = "https://llm.example.com/v1"
    api_token = "sk-test"
    model = "gpt-4o"
    resolved_opencode_model = "openai-compat/gpt-4o"


def test_build_agent_environment_includes_review_and_credentials() -> None:
    review = make_review_row()
    repo = make_repo_integration_row(github_webhook_secret="whsec")
    credentials = ResolvedGitCredentials(github_token="ghp_test")
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo,
        llm_provider=_LlmProvider(),
        git_credentials=credentials,
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_GITHUB_TOKEN"] == "ghp_test"
    assert env["COGITO_REVIEW_REPO_FULL_NAME"] == review.repo_full_name


def test_build_agent_environment_includes_ado_credentials() -> None:
    review = make_review_row()
    repo = make_repo_integration_row(
        git_provider="azure-devops",
        repo_full_name="org/project/repo",
        ado_organization="org",
        ado_project="project",
    )
    credentials = ResolvedGitCredentials(ado_pat="ado-pat")
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo,
        llm_provider=_LlmProvider(),
        git_credentials=credentials,
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_ADO_PAT"] == "ado-pat"


def test_build_agent_environment_includes_gitlab_credentials() -> None:
    review = make_review_row()
    repo = make_repo_integration_row(
        git_provider="gitlab",
        gitlab_base_url="https://gitlab.example.com",
    )
    credentials = ResolvedGitCredentials(
        gitlab_token="gl-token",
        gitlab_base_url="https://gitlab.example.com",
    )
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo,
        llm_provider=_LlmProvider(),
        git_credentials=credentials,
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_GITLAB_TOKEN"] == "gl-token"


def test_build_agent_environment_includes_bitbucket_credentials() -> None:
    review = make_review_row()
    repo = make_repo_integration_row(git_provider="bitbucket")
    credentials = ResolvedGitCredentials(bitbucket_token="bb-token")
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo,
        llm_provider=_LlmProvider(),
        git_credentials=credentials,
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_BITBUCKET_TOKEN"] == "bb-token"


def test_build_agent_environment_includes_bitbucket_dc_credentials() -> None:
    review = make_review_row()
    repo = make_repo_integration_row(
        git_provider="bitbucket-dc",
        bitbucket_dc_base_url="https://bb.example.com",
    )
    credentials = ResolvedGitCredentials(
        bitbucket_dc_token="bbdc-token",
        bitbucket_dc_base_url="https://bb.example.com",
    )
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo,
        llm_provider=_LlmProvider(),
        git_credentials=credentials,
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_BITBUCKET_DC_TOKEN"] == "bbdc-token"


def test_build_agent_environment_includes_custom_system_prompt() -> None:
    env = build_agent_environment(
        review_id="review-id",
        review=make_review_row(),
        repo_integration=make_repo_integration_row(system_prompt="Custom prompt"),
        llm_provider=_LlmProvider(),
        git_credentials=ResolvedGitCredentials(github_token="token"),
        infra=_infra(),
        org_settings=_org_settings(default_system_prompt="Org prompt"),
    )
    assert env["COGITO_REVIEW_SYSTEM_PROMPT"] == "Org prompt\n\nCustom prompt"


def test_build_agent_environment_omits_system_prompt_when_default() -> None:
    env = build_agent_environment(
        review_id="review-id",
        review=make_review_row(),
        repo_integration=make_repo_integration_row(system_prompt=""),
        llm_provider=_LlmProvider(),
        git_credentials=ResolvedGitCredentials(github_token="token"),
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert "COGITO_REVIEW_SYSTEM_PROMPT" not in env


def test_build_agent_environment_requires_callback_config() -> None:
    with pytest.raises(ValueError, match="COGITO_REVIEW_AGENT_CALLBACK_URL"):
        build_agent_environment(
            review_id="review-id",
            review=make_review_row(),
            repo_integration=make_repo_integration_row(),
            llm_provider=_LlmProvider(),
            git_credentials=ResolvedGitCredentials(github_token="token"),
            infra=_infra(agent_callback_url=""),
            org_settings=_org_settings(),
        )


def test_build_agent_environment_includes_followup_env_keys() -> None:
    from uuid import uuid4

    parent_id = uuid4()
    artifact_id = uuid4()
    review = make_review_row(
        review_type="followup",
        parent_review_id=parent_id,
        comment_artifact_id=artifact_id,
        thread_root_remote_comment_id="3522231672",
        trigger_body="what is this fix",
        comment_kind="inline",
    )
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=make_repo_integration_row(),
        llm_provider=_LlmProvider(),
        git_credentials=ResolvedGitCredentials(github_token="token"),
        infra=_infra(),
        org_settings=_org_settings(),
    )
    assert env["COGITO_REVIEW_REVIEW_TYPE"] == "followup"
    assert env["COGITO_REVIEW_THREAD_ROOT_REMOTE_COMMENT_ID"] == "3522231672"
    assert env["COGITO_REVIEW_TRIGGER_BODY"] == "what is this fix"
    assert env["COGITO_REVIEW_COMMENT_KIND"] == "inline"
    assert env["COGITO_REVIEW_OPENCODE_AGENT"] == "comment-responder"
