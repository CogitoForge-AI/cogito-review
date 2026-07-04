from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

BITBUCKET_AUTHORIZE_URL = "https://bitbucket.org/site/oauth2/authorize"
BITBUCKET_TOKEN_URL = "https://bitbucket.org/site/oauth2/access_token"
BITBUCKET_API_BASE = "https://api.bitbucket.org/2.0"


@dataclass(frozen=True, slots=True)
class BitbucketOAuthTokens:
    access_token: str
    refresh_token: str
    expires_at: int
    token_type: str = "bearer"


@dataclass(frozen=True, slots=True)
class BitbucketOAuthUser:
    uuid: str
    username: str
    display_name: str


def normalize_bitbucket_workspace(workspace: str) -> str:
    """Normalize Bitbucket workspace slug stored in connection instance_url."""
    trimmed = workspace.strip().rstrip("/")
    if not trimmed:
        msg = "Bitbucket workspace slug is required"
        raise ValueError(msg)
    return trimmed.lower()


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
) -> str:
    query = urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
        }
    )
    return f"{BITBUCKET_AUTHORIZE_URL}?{query}"


def bitbucket_api_headers(token: str) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


class BitbucketOAuthError(ValueError):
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


def _basic_auth_header(client_id: str, client_secret: str) -> str:
    encoded = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    return f"Basic {encoded}"


def _oauth_error_from_response(response: httpx.Response) -> BitbucketOAuthError:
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
            "Bitbucket rejected the OAuth consumer credentials. Verify OAuth Key "
            "and Secret, and ensure the callback URL matches exactly."
        )
    elif error_description:
        message = error_description
    elif error:
        message = error
    else:
        message = f"Bitbucket OAuth request failed (HTTP {response.status_code})"

    return BitbucketOAuthError(
        message,
        status_code=response.status_code,
        error=error,
        error_description=error_description,
    )


def _parse_token_response(data: dict) -> BitbucketOAuthTokens:
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    expires_in = data.get("expires_in")
    if not isinstance(access_token, str) or not access_token:
        msg = "Bitbucket OAuth token response missing access_token"
        raise ValueError(msg)
    if not isinstance(refresh_token, str) or not refresh_token:
        msg = "Bitbucket OAuth token response missing refresh_token"
        raise ValueError(msg)
    if not isinstance(expires_in, int):
        if isinstance(expires_in, str) and expires_in.isdigit():
            expires_in = int(expires_in)
        else:
            msg = "Bitbucket OAuth token response missing expires_in"
            raise ValueError(msg)
    token_type = data.get("token_type")
    return BitbucketOAuthTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=int(time.time()) + expires_in,
        token_type=str(token_type) if isinstance(token_type, str) else "bearer",
    )


async def exchange_authorization_code(
    *,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
) -> BitbucketOAuthTokens:
    headers = {
        "Authorization": _basic_auth_header(client_id, client_secret),
        "Content-Type": "application/x-www-form-urlencoded",
    }
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(BITBUCKET_TOKEN_URL, headers=headers, data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Bitbucket OAuth token response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def refresh_access_token(
    *,
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> BitbucketOAuthTokens:
    headers = {
        "Authorization": _basic_auth_header(client_id, client_secret),
        "Content-Type": "application/x-www-form-urlencoded",
    }
    payload = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(BITBUCKET_TOKEN_URL, headers=headers, data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Bitbucket OAuth refresh response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def get_current_user(token: str) -> BitbucketOAuthUser:
    headers = bitbucket_api_headers(token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{BITBUCKET_API_BASE}/user", headers=headers)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Bitbucket user response"
        raise ValueError(msg)
    user_uuid = data.get("uuid")
    username = data.get("username")
    display_name = data.get("display_name")
    if not isinstance(user_uuid, str) or not user_uuid:
        msg = "Bitbucket user response missing uuid"
        raise ValueError(msg)
    if not isinstance(username, str) or not username:
        msg = "Bitbucket user response missing username"
        raise ValueError(msg)
    return BitbucketOAuthUser(
        uuid=user_uuid,
        username=username,
        display_name=str(display_name) if isinstance(display_name, str) else username,
    )


async def validate_bitbucket_workspace_access(
    token: str,
    workspace: str,
) -> None:
    normalized = normalize_bitbucket_workspace(workspace)
    headers = bitbucket_api_headers(token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(
            f"{BITBUCKET_API_BASE}/repositories/{normalized}",
            headers=headers,
            params={"pagelen": 1},
        )
    if response.status_code == 401:
        msg = "Bitbucket OAuth token is invalid or expired"
        raise ValueError(msg)
    if response.status_code == 403:
        msg = (
            f"Insufficient Bitbucket permissions to access workspace '{normalized}'. "
            "Verify the OAuth consumer permissions and workspace slug."
        )
        raise ValueError(msg)
    if response.status_code == 404:
        msg = f"Bitbucket workspace '{normalized}' was not found or is not accessible"
        raise ValueError(msg)
    if response.status_code >= 400:
        msg = (
            f"Bitbucket API returned HTTP {response.status_code} "
            f"while validating workspace '{normalized}'"
        )
        raise ValueError(msg)
