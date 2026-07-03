from __future__ import annotations

from app.services.git_connection_providers.base import GitConnectionProvider
from app.services.git_connection_providers.github_app import (
    GithubAppGitConnectionProvider,
)
from app.services.git_connection_providers.pat import PatGitConnectionProvider

_PROVIDERS: dict[str, GitConnectionProvider] = {
    "pat": PatGitConnectionProvider(),
    "app": GithubAppGitConnectionProvider(),
}


def get_git_connection_provider(auth_type: str) -> GitConnectionProvider:
    provider = _PROVIDERS.get(auth_type)
    if provider is None:
        msg = f"Unsupported git connection auth type: {auth_type}"
        raise ValueError(msg)
    return provider
