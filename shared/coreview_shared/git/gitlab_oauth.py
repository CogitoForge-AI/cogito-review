from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from coreview_shared.git.gitlab import DEFAULT_GITLAB_BASE_URL

logger = logging.getLogger(__name__)

DEFAULT_GITLAB_OAUTH_SCOPES = "api read_repository read_user"


@dataclass(frozen=True, slots=True)
class GitLabOAuthTokens:
    access_token: str
    refresh_token: str
    expires_at: int
    token_type: str = "bearer"


@dataclass(frozen=True, slots=True)
class GitLabOAuthUser:
    id: int
    username: str
    name: str


@dataclass(frozen=True, slots=True)
class GitLabPkcePair:
    code_verifier: str
    code_challenge: str


def normalize_gitlab_instance_url(url: str, *, allow_http: bool = True) -> str:
    trimmed = url.strip().rstrip("/")
    if not trimmed:
        return ""
    if not allow_http and trimmed.startswith("http://"):
        msg = "HTTP GitLab instance URLs are not allowed"
        raise ValueError(msg)
    if not trimmed.startswith(("http://", "https://")):
        trimmed = f"https://{trimmed}"
    return trimmed


def resolve_gitlab_api_base(instance_url: str) -> str:
    normalized = normalize_gitlab_instance_url(instance_url)
    base = normalized or DEFAULT_GITLAB_BASE_URL
    return f"{base.rstrip('/')}/api/v4"


def resolve_gitlab_oauth_base(instance_url: str) -> str:
    normalized = normalize_gitlab_instance_url(instance_url)
    return (normalized or DEFAULT_GITLAB_BASE_URL).rstrip("/")


async def validate_gitlab_instance(instance_url: str) -> None:
    base = resolve_gitlab_oauth_base(instance_url)
    async with httpx.AsyncClient(timeout=15.0) as client:
        version_response = await client.get(f"{base}/api/v4/version")
        if version_response.status_code < 400:
            return

        # gitlab.com no longer exposes /api/v4/version without auth; OAuth
        # discovery is a stable public health check for SaaS and self-hosted.
        discovery_response = await client.get(f"{base}/oauth/discovery/keys")
        if discovery_response.status_code < 400:
            return

        status_code = discovery_response.status_code
        if version_response.status_code < status_code:
            status_code = version_response.status_code
        msg = f"GitLab instance is not reachable (HTTP {status_code})"
        raise ValueError(msg)


def generate_pkce_pair() -> GitLabPkcePair:
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return GitLabPkcePair(
        code_verifier=code_verifier,
        code_challenge=code_challenge,
    )


def build_authorize_url(
    *,
    instance_url: str,
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str = "",
    scopes: str = DEFAULT_GITLAB_OAUTH_SCOPES,
) -> str:
    base = resolve_gitlab_oauth_base(instance_url)
    query: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
        "scope": scopes,
    }
    if code_challenge:
        query["code_challenge"] = code_challenge
        query["code_challenge_method"] = "S256"
    params = urlencode(query)
    return f"{base}/oauth/authorize?{params}"


def gitlab_api_headers(token: str) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if not token:
        return headers
    if token.startswith(("glpat-", "glptt-", "gldt-")):
        headers["PRIVATE-TOKEN"] = token
    else:
        headers["Authorization"] = f"Bearer {token}"
    return headers


class GitLabOAuthError(ValueError):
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


def _oauth_error_from_response(response: httpx.Response) -> GitLabOAuthError:
    error = ""
    error_description = ""
    try:
        data = response.json()
        if isinstance(data, dict):
            error = str(data.get("error", "") or "")
            error_description = str(data.get("error_description", "") or "")
    except ValueError:
        pass

    if response.status_code == 401 and error == "invalid_client":
        message = (
            "GitLab rejected the OAuth application credentials. Verify Application ID "
            "and Secret, ensure the app is marked Confidential for server-side use, "
            "and that the redirect URI matches exactly."
        )
    elif error_description:
        message = error_description
    elif error:
        message = error
    else:
        message = f"GitLab OAuth request failed (HTTP {response.status_code})"

    return GitLabOAuthError(
        message,
        status_code=response.status_code,
        error=error,
        error_description=error_description,
    )


def _parse_token_response(data: dict) -> GitLabOAuthTokens:
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    expires_in = data.get("expires_in")
    created_at = data.get("created_at")
    if not isinstance(access_token, str) or not access_token:
        msg = "GitLab OAuth token response missing access_token"
        raise ValueError(msg)
    if not isinstance(refresh_token, str) or not refresh_token:
        msg = "GitLab OAuth token response missing refresh_token"
        raise ValueError(msg)
    if not isinstance(expires_in, int):
        msg = "GitLab OAuth token response missing expires_in"
        raise ValueError(msg)
    if not isinstance(created_at, int):
        import time

        created_at = int(time.time())
    token_type = data.get("token_type")
    return GitLabOAuthTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=created_at + expires_in,
        token_type=str(token_type) if isinstance(token_type, str) else "bearer",
    )


async def exchange_authorization_code(
    *,
    instance_url: str,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
    code_verifier: str = "",
) -> GitLabOAuthTokens:
    base = resolve_gitlab_oauth_base(instance_url)
    payload: dict[str, str] = {
        "client_id": client_id,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }
    if code_verifier:
        payload["code_verifier"] = code_verifier
    else:
        payload["client_secret"] = client_secret
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{base}/oauth/token", data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitLab OAuth token response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def refresh_access_token(
    *,
    instance_url: str,
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> GitLabOAuthTokens:
    base = resolve_gitlab_oauth_base(instance_url)
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{base}/oauth/token", data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitLab OAuth refresh response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def revoke_oauth_token(
    *,
    instance_url: str,
    client_id: str,
    client_secret: str,
    token: str,
) -> None:
    trimmed_token = token.strip()
    if not trimmed_token:
        logger.warning("Skipping GitLab OAuth revoke because token is empty")
        return
    base = resolve_gitlab_oauth_base(instance_url)
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "token": trimmed_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{base}/oauth/revoke", data=payload)
    if response.status_code >= 400:
        logger.warning(
            "GitLab OAuth revoke returned HTTP %s for instance %s",
            response.status_code,
            instance_url or "gitlab.com",
        )


async def get_current_user(
    token: str,
    *,
    instance_url: str,
) -> GitLabOAuthUser:
    api_base = resolve_gitlab_api_base(instance_url)
    headers = gitlab_api_headers(token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{api_base}/user", headers=headers)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected GitLab user response"
        raise ValueError(msg)
    user_id = data.get("id")
    username = data.get("username")
    name = data.get("name")
    if not isinstance(user_id, int) or not isinstance(username, str) or not username:
        msg = "GitLab user response missing id or username"
        raise ValueError(msg)
    return GitLabOAuthUser(
        id=user_id,
        username=username,
        name=str(name) if isinstance(name, str) else username,
    )
