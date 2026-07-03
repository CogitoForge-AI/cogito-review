from datetime import UTC, datetime
from uuid import uuid4

from app.config import ReviewRuntimeConfig
from app.repositories.llm_providers import LlmProviderRow
from app.repositories.organizations import DEFAULT_ORG_ID
from app.services.git_credentials import ResolvedGitCredentials
from app.services.provider_resolution import build_review_runtime_config
from tests.helpers.git_connections import make_repo_integration_row


def _llm_row() -> LlmProviderRow:
    now = datetime.now(UTC)
    return LlmProviderRow(
        id=uuid4(),
        organization_id=DEFAULT_ORG_ID,
        name="Default",
        provider_id="openai-compat",
        base_url="https://llm.example.com/v1",
        api_token="sk-abc",
        model="my-model",
        opencode_model="",
        is_default=True,
        enabled=True,
        created_at=now,
        updated_at=now,
    )


def test_build_review_runtime_config_uses_connection_credentials() -> None:
    llm = _llm_row()
    repo = make_repo_integration_row()
    credentials = ResolvedGitCredentials(github_token="token")
    cfg = build_review_runtime_config(repo, llm, git_credentials=credentials)
    assert cfg.github_token == "token"
    assert cfg.llm_base_url == "https://llm.example.com/v1"
    assert cfg.resolved_opencode_model == "openai-compat/my-model"


def test_review_runtime_config_resolved_opencode_model_override() -> None:
    cfg = ReviewRuntimeConfig(
        git_provider="github",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
        opencode_model="custom/other",
    )
    assert cfg.resolved_opencode_model == "custom/other"


def test_repo_integration_matches_repo() -> None:
    repo = make_repo_integration_row()
    assert repo.matches_repo("acme/app") is True
    assert repo.matches_repo("other/app") is False

    catch_all = make_repo_integration_row(repo_full_name="")
    assert catch_all.matches_repo("any/repo") is True
