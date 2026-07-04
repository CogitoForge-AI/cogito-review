from __future__ import annotations

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_providers.ado_oauth import (
    AdoOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.base import GitConnectionProvider
from app.services.git_connection_providers.bitbucket_oauth import (
    BitbucketOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.github_app import (
    GithubAppGitConnectionProvider,
)
from app.services.git_connection_providers.gitlab_oauth import (
    GitLabOAuthGitConnectionProvider,
)
from app.services.git_connection_providers.pat import PatGitConnectionProvider

_PAT_PROVIDER = PatGitConnectionProvider()

_PROVIDERS: dict[tuple[str, str], GitConnectionProvider] = {
    ("github", "app"): GithubAppGitConnectionProvider(),
    ("github", "pat"): _PAT_PROVIDER,
    ("gitlab", "pat"): _PAT_PROVIDER,
    ("gitlab", "oauth"): GitLabOAuthGitConnectionProvider(),
    ("azure-devops", "pat"): _PAT_PROVIDER,
    ("azure-devops", "oauth"): AdoOAuthGitConnectionProvider(),
    ("bitbucket", "pat"): _PAT_PROVIDER,
    ("bitbucket", "oauth"): BitbucketOAuthGitConnectionProvider(),
    ("bitbucket-dc", "pat"): _PAT_PROVIDER,
}


def register_git_connection_provider(
    git_provider: str,
    auth_type: str,
    provider: GitConnectionProvider,
) -> None:
    _PROVIDERS[(git_provider, auth_type)] = provider


def get_git_connection_provider(
    connection: GitProviderConnectionRow,
) -> GitConnectionProvider:
    key = (connection.git_provider, connection.auth_type)
    provider = _PROVIDERS.get(key)
    if provider is None:
        msg = f"Unsupported git connection: {key}"
        raise ValueError(msg)
    return provider
