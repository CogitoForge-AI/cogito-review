from datetime import UTC, datetime
from uuid import uuid4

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


def test_build_review_runtime_config() -> None:
    repo = make_repo_integration_row()
    llm = _llm_row()
    credentials = ResolvedGitCredentials(github_token="token")
    runtime = build_review_runtime_config(repo, llm, git_credentials=credentials)
    assert runtime.github_token == "token"
    assert runtime.github_webhook_secret == repo.github_webhook_secret
