from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

GITHUB_OAUTH_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_OAUTH_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"

DEFAULT_GITHUB_OAUTH_SCOPES = "repo read:user admin:repo_hook"


@dataclass(frozen=True, slots=True)
class GitHubOAuthTokens:
    access_token: str
    refresh_token: str
    expires_at: int
    token_type: str = "bearer"
    scope: str = ""


@dataclass(frozen=True, slots=True)
class GitHubOAuthUser:
    id: int
    login: str
    name: str


class GitHubOAuthError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error: str = "",
        error_description: str = "",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error = error
        self.error_description = error_description


def github_api_headers(token: str) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    scopes: str = DEFAULT_GITHUB_OAUTH_SCOPES,
) -> str:
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "scope": scopes,
        }
    )
    return f"{GITHUB_OAUTH_AUTHORIZE_URL}?{params}"


def _oauth_error_from_response(response: httpx.Response) -> GitHubOAuthError:
    error = ""
    error_description = ""
    try:
        data = response.json()
        if isinstance(data, dict):
            error = str(data.get("error", "") or "")
            error_description = str(data.get("error_description", "") or "")
    except ValueError:
        pass

    if response.status_code == 401 and error in {
        "incorrect_client_credentials",
        "invalid_client",
    }:
        message = (
            "GitHub rejected the OAuth application credentials. Verify Client ID "
            "and Client Secret and ensure the redirect URI matches exactly."
        )
    elif error_description:
        message = error_description
    elif error:
        message = error
    else:
        message = f"GitHub OAuth request failed (HTTP {response.status_code})"

    return GitHubOAuthError(
        message,
        status_code=response.status_code,
        error=error,
        error_description=error_description,
    )


def _parse_token_response(data: dict) -> GitHubOAuthTokens:
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    expires_in = data.get("expires_in")
    if not isinstance(access_token, str) or not access_token:
        msg = "GitHub OAuth token response missing access_token"
        raise ValueError(msg)
    if not isinstance(refresh_token, str) or not refresh_token:
        msg = (
            "GitHub OAuth token response missing refresh_token. Enable refresh tokens "
            "in the GitHub OAuth App settings and reconnect."
        )
        raise ValueError(msg)
    if not isinstance(expires_in, int):
        msg = "GitHub OAuth token response missing expires_in"
        raise ValueError(msg)
    token_type = data.get("token_type")
    scope = data.get("scope")
    return GitHubOAuthTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=int(time.time()) + expires_in,
        token_type=str(token_type) if isinstance(token_type, str) else "bearer",
        scope=str(scope) if isinstance(scope, str) else "",
    )


async def exchange_authorization_code(
    *,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
) -> GitHubOAuthTokens:
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
    }
    headers = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            GITHUB_OAUTH_ACCESS_TOKEN_URL,
            data=payload,
            headers=headers,
        )
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitHub OAuth token response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def refresh_access_token(
    *,
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> GitHubOAuthTokens:
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    headers = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            GITHUB_OAUTH_ACCESS_TOKEN_URL,
            data=payload,
            headers=headers,
        )
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitHub OAuth refresh response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def revoke_oauth_token(
    *,
    client_id: str,
    client_secret: str,
    token: str,
) -> None:
    trimmed_token = token.strip()
    if not trimmed_token:
        logger.warning("Skipping GitHub OAuth revoke because token is empty")
        return
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.delete(
            f"{GITHUB_API_BASE}/applications/{client_id}/token",
            json={"access_token": trimmed_token},
            auth=(client_id, client_secret),
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
            },
        )
    if response.status_code >= 400:
        logger.warning(
            "GitHub OAuth revoke returned HTTP %s for client_id %s",
            response.status_code,
            client_id,
        )


async def get_current_user(token: str) -> GitHubOAuthUser:
    headers = github_api_headers(token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{GITHUB_API_BASE}/user", headers=headers)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitHub user response"
        raise ValueError(msg)
    user_id = data.get("id")
    login = data.get("login")
    name = data.get("name")
    if not isinstance(user_id, int) or not isinstance(login, str) or not login:
        msg = "GitHub user response missing id or login"
        raise ValueError(msg)
    return GitHubOAuthUser(
        id=user_id,
        login=login,
        name=str(name) if isinstance(name, str) else login,
    )
