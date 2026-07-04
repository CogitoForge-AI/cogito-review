from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

from app.config import ReviewRuntimeConfig
from app.repositories.repo_integrations import RepoIntegrationRow
from tests.helpers.git_connections import make_repo_integration_row
from tests.helpers.org_settings import sample_org_settings


def mock_review_runtime_config(**overrides: object) -> ReviewRuntimeConfig:
    defaults: dict[str, object] = {
        "git_provider": "github",
        "github_webhook_secret": "secret",
        "github_token": "token",
        "llm_provider_id": "openai-compat",
        "llm_base_url": "https://api.example.com/v1",
        "llm_api_token": "sk-test",
        "llm_model": "gpt-4o",
    }
    defaults.update(overrides)
    return ReviewRuntimeConfig(**defaults)  # type: ignore[arg-type]


def make_test_repo_integration(**overrides: object) -> RepoIntegrationRow:
    defaults: dict[str, object] = {"github_webhook_secret": "secret"}
    defaults.update(overrides)
    return make_repo_integration_row(**defaults)


@contextmanager
def runtime_config_patch(**overrides: object) -> Iterator[None]:
    org = sample_org_settings()
    with (
        patch(
            "app.api.v1.webhooks.build_review_runtime_config_for_integration",
            AsyncMock(return_value=mock_review_runtime_config(**overrides)),
        ),
        patch(
            "app.api.v1.webhooks.ensure_organization_settings",
            AsyncMock(return_value=org),
        ),
    ):
        yield
