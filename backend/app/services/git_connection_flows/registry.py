from __future__ import annotations

from app.services.git_connection_flows.ado_oauth_flow import AdoOAuthFlow
from app.services.git_connection_flows.base import (
    GitAppConnectionFlow,
    OAuthConnectionFlow,
)
from app.services.git_connection_flows.bitbucket_oauth_flow import BitbucketOAuthFlow
from app.services.git_connection_flows.github_app_flow import GithubAppFlow
from app.services.git_connection_flows.gitlab_oauth_flow import GitLabOAuthFlow

OAUTH_FLOWS: dict[str, OAuthConnectionFlow] = {
    "gitlab": GitLabOAuthFlow(),
    "azure-devops": AdoOAuthFlow(),
    "bitbucket": BitbucketOAuthFlow(),
}

GIT_APP_FLOWS: dict[str, GitAppConnectionFlow] = {
    "github": GithubAppFlow(),
}


def get_oauth_flow(provider: str) -> OAuthConnectionFlow:
    flow = OAUTH_FLOWS.get(provider)
    if flow is None:
        msg = f"Unsupported OAuth git provider: {provider}"
        raise ValueError(msg)
    return flow


def get_git_app_flow(provider: str) -> GitAppConnectionFlow:
    flow = GIT_APP_FLOWS.get(provider)
    if flow is None:
        msg = f"Unsupported Git App provider: {provider}"
        raise ValueError(msg)
    return flow
