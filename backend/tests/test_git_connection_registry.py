from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.ado_oauth import (
    AdoOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.bitbucket_oauth import (
    BitbucketOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.github_app import (
    GithubAppGitConnectionProvider,
)
from app.services.git_connection_providers.github_oauth import (
    GithubOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.gitlab_oauth import (
    GitLabOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.registry import get_git_connection_provider


def _row(*, git_provider: str, auth_type: str) -> GitProviderConnectionRow:
    now = datetime.now(tz=UTC)
    return GitProviderConnectionRow(
        id=uuid4(),
        team_id=uuid4(),
        git_provider=git_provider,
        instance_url="",
        auth_type=auth_type,
        external_account_id="",
        installation_id=1 if auth_type == "app" else None,
        encrypted_secrets={},
        connected_by_user_id=None,
        connected_at=now,
        revoked_at=None,
        created_at=now,
        updated_at=now,
    )


def test_registry_routes_github_app() -> None:
    provider = get_git_connection_provider(_row(git_provider="github", auth_type="app"))
    assert isinstance(provider, GithubAppGitConnectionProvider)


def test_registry_routes_github_oauth() -> None:
    provider = get_git_connection_provider(
        _row(git_provider="github", auth_type="oauth")
    )
    assert isinstance(provider, GithubOAuthGitConnectionProvider)


def test_registry_routes_gitlab_oauth() -> None:
    row = _row(git_provider="gitlab", auth_type="oauth")
    provider = get_git_connection_provider(row)
    assert isinstance(provider, GitLabOAuthGitConnectionProvider)


def test_registry_routes_ado_oauth() -> None:
    provider = get_git_connection_provider(
        _row(git_provider="azure-devops", auth_type="oauth")
    )
    assert isinstance(provider, AdoOAuthGitConnectionProvider)


def test_registry_routes_bitbucket_oauth() -> None:
    provider = get_git_connection_provider(
        _row(git_provider="bitbucket", auth_type="oauth")
    )
    assert isinstance(provider, BitbucketOAuthGitConnectionProvider)


def test_registry_rejects_unknown_pair() -> None:
    with pytest.raises(ValueError, match="Unsupported git connection"):
        get_git_connection_provider(
            _row(git_provider="bitbucket-dc", auth_type="oauth")
        )


def test_registry_rejects_pat_connections() -> None:
    with pytest.raises(ValueError, match="Unsupported git connection"):
        get_git_connection_provider(_row(git_provider="gitlab", auth_type="pat"))
