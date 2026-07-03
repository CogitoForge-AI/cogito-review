import pytest

from app.config import CodeReviewSettings
from app.services.git_credentials import ResolvedGitCredentials
from app.services.review_job_prepare import build_agent_environment
from tests.conftest import make_review_row
from tests.helpers.git_connections import make_repo_integration_row


def _infra(**overrides: object) -> CodeReviewSettings:
    defaults = {
        "agent_callback_url": "http://callback.example/hook",
        "agent_callback_secret": "callback-secret",
        "opencode_agent": "code-reviewer",
        "opencode_log_level": "INFO",
        "review_timeout_seconds": 600,
        "workspace_root": "/workspaces",
    }
    defaults.update(overrides)
    return CodeReviewSettings(**defaults)  # type: ignore[arg-type]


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
    )
    assert env["COGITO_REVIEW_SYSTEM_PROMPT"] == "Custom prompt"


def test_build_agent_environment_omits_system_prompt_when_default() -> None:
    env = build_agent_environment(
        review_id="review-id",
        review=make_review_row(),
        repo_integration=make_repo_integration_row(system_prompt=""),
        llm_provider=_LlmProvider(),
        git_credentials=ResolvedGitCredentials(github_token="token"),
        infra=_infra(),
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
        )
