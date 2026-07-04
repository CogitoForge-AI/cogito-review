from unittest.mock import patch

import pytest

from app.config import CodeReviewSettings
from app.services.git_connection_providers.gitlab_oauth import gitlab_oauth_redirect_uri
from app.services.public_urls import public_api_base_url
from tests.helpers.org_settings import sample_org_settings


@pytest.mark.parametrize(
    ("agent_callback_url", "expected"),
    [
        (
            "http://api:8000/api/v1/agent/review-events",
            "http://localhost:8000",
        ),
        (
            "http://localhost:8000/api/v1/agent/review-events",
            "http://localhost:8000",
        ),
        (
            "https://review.example.com/api/v1/agent/review-events",
            "https://review.example.com",
        ),
        (
            "http://10.0.0.5:8000/api/v1/agent/review-events",
            "http://10.0.0.5:8000",
        ),
    ],
)
def test_public_api_base_url_derives_from_agent_callback(
    agent_callback_url: str,
    expected: str,
) -> None:
    infra = CodeReviewSettings(agent_callback_url=agent_callback_url)
    org = sample_org_settings(public_api_url="")
    assert public_api_base_url(org, infra) == expected


def test_public_api_base_url_uses_explicit_override() -> None:
    infra = CodeReviewSettings(
        agent_callback_url="http://api:8000/api/v1/agent/review-events",
    )
    org = sample_org_settings(public_api_url="https://api.example.com/")
    assert public_api_base_url(org, infra) == "https://api.example.com"


def test_gitlab_oauth_redirect_uri() -> None:
    infra = CodeReviewSettings(
        agent_callback_url="http://api:8000/api/v1/agent/review-events",
    )
    org = sample_org_settings(public_api_url="")
    with (
        patch(
            "app.services.system_settings.get_cached_organization_settings",
            return_value=org,
        ),
        patch(
            "app.config.get_code_review_settings",
            return_value=infra,
        ),
    ):
        assert (
            gitlab_oauth_redirect_uri()
            == "http://localhost:8000/api/v1/gitlab/oauth/callback"
        )
