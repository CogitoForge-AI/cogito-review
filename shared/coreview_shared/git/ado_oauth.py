from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

# Azure DevOps resource ID for Microsoft Entra delegated permissions.
# Future: platform-wide Entra app (Option A) can reuse this module with env credentials.
ADO_RESOURCE_ID = "499b84ac-1321-427f-aa17-267ca6975798"
DEFAULT_ADO_OAUTH_SCOPES = f"{ADO_RESOURCE_ID}/.default offline_access"
GRAPH_API_BASE = "https://graph.microsoft.com/v1.0"
ADO_API_VERSION = "7.1"


@dataclass(frozen=True, slots=True)
class AdoOAuthTokens:
    access_token: str
    refresh_token: str
    expires_at: int
    token_type: str = "Bearer"


@dataclass(frozen=True, slots=True)
class AdoOAuthUser:
    id: str
    username: str
    name: str


def normalize_ado_organization(org: str) -> str:
    trimmed = org.strip().rstrip("/")
    if not trimmed:
        return ""
    if trimmed.startswith(("http://", "https://")):
        from urllib.parse import urlparse

        parsed = urlparse(trimmed)
        segments = [segment for segment in parsed.path.split("/") if segment]
        if segments:
            return segments[0].lower()
        if parsed.netloc and "dev.azure.com" in parsed.netloc:
            return ""
    return trimmed.lower()


def normalize_entra_tenant_id(tenant_id: str) -> str:
    trimmed = tenant_id.strip()
    if not trimmed:
        msg = "Entra tenant ID is required"
        raise ValueError(msg)
    return trimmed


def entra_authorize_base(tenant_id: str) -> str:
    tenant = normalize_entra_tenant_id(tenant_id)
    return f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0"


def build_authorize_url(
    *,
    tenant_id: str,
    client_id: str,
    redirect_uri: str,
    state: str,
    scopes: str = DEFAULT_ADO_OAUTH_SCOPES,
) -> str:
    base = entra_authorize_base(tenant_id)
    query = urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": scopes,
            "state": state,
        }
    )
    return f"{base}/authorize?{query}"


def ado_api_headers(token: str, *, use_bearer: bool = True) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if not token:
        return headers
    if use_bearer:
        headers["Authorization"] = f"Bearer {token}"
    else:
        import base64

        encoded = base64.b64encode(f":{token}".encode()).decode()
        headers["Authorization"] = f"Basic {encoded}"
    return headers


class AdoOAuthError(ValueError):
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


def _oauth_error_from_response(response: httpx.Response) -> AdoOAuthError:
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
            "Microsoft Entra rejected the application credentials. Verify Application "
            "(client) ID and Secret, and that the redirect URI matches exactly."
        )
    elif error_description:
        message = error_description
    elif error:
        message = error
    else:
        message = f"Microsoft Entra OAuth request failed (HTTP {response.status_code})"

    return AdoOAuthError(
        message,
        status_code=response.status_code,
        error=error,
        error_description=error_description,
    )


def _parse_token_response(data: dict) -> AdoOAuthTokens:
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    expires_in = data.get("expires_in")
    if not isinstance(access_token, str) or not access_token:
        msg = "Entra OAuth token response missing access_token"
        raise ValueError(msg)
    if not isinstance(refresh_token, str) or not refresh_token:
        msg = "Entra OAuth token response missing refresh_token"
        raise ValueError(msg)
    if not isinstance(expires_in, int):
        msg = "Entra OAuth token response missing expires_in"
        raise ValueError(msg)
    token_type = data.get("token_type")
    return AdoOAuthTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=int(time.time()) + expires_in,
        token_type=str(token_type) if isinstance(token_type, str) else "Bearer",
    )


async def exchange_authorization_code(
    *,
    tenant_id: str,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
    scopes: str = DEFAULT_ADO_OAUTH_SCOPES,
) -> AdoOAuthTokens:
    base = entra_authorize_base(tenant_id)
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "scope": scopes,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{base}/token", data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Entra OAuth token response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def refresh_access_token(
    *,
    tenant_id: str,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    scopes: str = DEFAULT_ADO_OAUTH_SCOPES,
) -> AdoOAuthTokens:
    base = entra_authorize_base(tenant_id)
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "scope": scopes,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{base}/token", data=payload)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Entra OAuth refresh response"
        raise ValueError(msg)
    return _parse_token_response(data)


async def get_current_user(token: str) -> AdoOAuthUser:
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{GRAPH_API_BASE}/me", headers=headers)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
        data = response.json()
    if not isinstance(data, dict):
        msg = "Unexpected Microsoft Graph user response"
        raise ValueError(msg)
    user_id = data.get("id")
    username = data.get("userPrincipalName") or data.get("mail")
    name = data.get("displayName")
    if not isinstance(user_id, str) or not user_id:
        msg = "Microsoft Graph user response missing id"
        raise ValueError(msg)
    if not isinstance(username, str) or not username:
        msg = "Microsoft Graph user response missing userPrincipalName"
        raise ValueError(msg)
    return AdoOAuthUser(
        id=user_id,
        username=username,
        name=str(name) if isinstance(name, str) else username,
    )


async def validate_ado_organization(organization: str, token: str) -> None:
    org = normalize_ado_organization(organization)
    if not org:
        msg = "Azure DevOps organization name is required"
        raise ValueError(msg)
    headers = ado_api_headers(token)
    url = f"https://dev.azure.com/{org}/_apis/projects?api-version={ADO_API_VERSION}&$top=1"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=headers)
        if response.status_code >= 400:
            raise _oauth_error_from_response(response)
