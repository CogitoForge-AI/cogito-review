from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass
from datetime import datetime

import httpx
import jwt

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
DEFAULT_JWT_TTL_SECONDS = 540  # 9 minutes (GitHub max is 10)


@dataclass(frozen=True, slots=True)
class InstallationAccessToken:
    token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class GitHubInstallation:
    installation_id: int
    account_login: str
    account_id: int
    account_type: str


@dataclass(frozen=True, slots=True)
class GitHubInstallationRepository:
    id: int
    full_name: str
    name: str
    html_url: str | None


def normalize_private_key(raw: str) -> str:
    """Decode PEM from inline escaped newlines or base64-wrapped PEM."""
    value = raw.strip()
    if not value:
        msg = "GitHub App private key is empty"
        raise ValueError(msg)
    if "BEGIN" in value:
        return value.replace("\\n", "\n")
    try:
        decoded = base64.b64decode(value, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        msg = "GitHub App private key must be PEM or base64-encoded PEM"
        raise ValueError(msg) from exc
    if "BEGIN" not in decoded:
        msg = "GitHub App private key must be PEM or base64-encoded PEM"
        raise ValueError(msg)
    return decoded


def create_app_jwt(
    app_id: str,
    private_key_pem: str,
    *,
    ttl_seconds: int = DEFAULT_JWT_TTL_SECONDS,
) -> str:
    """Create a short-lived JWT for GitHub App authentication."""
    app_id_value = app_id.strip()
    if not app_id_value:
        msg = "GitHub App ID is required"
        raise ValueError(msg)
    pem = normalize_private_key(private_key_pem)
    now = int(time.time())
    payload = {
        "iat": now - 60,
        "exp": now + ttl_seconds,
        "iss": app_id_value,
    }
    return jwt.encode(payload, pem, algorithm="RS256")


def _app_headers(app_jwt: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {app_jwt}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _installation_headers(installation_token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {installation_token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _parse_expires_at(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


async def create_installation_access_token(
    app_id: str,
    private_key_pem: str,
    installation_id: int,
    *,
    client: httpx.AsyncClient | None = None,
) -> InstallationAccessToken:
    app_jwt = create_app_jwt(app_id, private_key_pem)
    url = f"{GITHUB_API_BASE}/app/installations/{installation_id}/access_tokens"
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        response = await http.post(url, headers=_app_headers(app_jwt))
        response.raise_for_status()
        data = response.json()
    finally:
        if owns_client:
            await http.aclose()
    token = str(data.get("token") or "")
    expires_raw = data.get("expires_at")
    if not token or not isinstance(expires_raw, str):
        msg = "GitHub installation access token response missing token or expires_at"
        raise ValueError(msg)
    return InstallationAccessToken(
        token=token,
        expires_at=_parse_expires_at(expires_raw),
    )


async def get_installation(
    app_id: str,
    private_key_pem: str,
    installation_id: int,
    *,
    client: httpx.AsyncClient | None = None,
) -> GitHubInstallation:
    app_jwt = create_app_jwt(app_id, private_key_pem)
    url = f"{GITHUB_API_BASE}/app/installations/{installation_id}"
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        response = await http.get(url, headers=_app_headers(app_jwt))
        response.raise_for_status()
        data = response.json()
    finally:
        if owns_client:
            await http.aclose()
    return _parse_installation_payload(data, installation_id)


def _parse_installation_payload(
    data: object,
    installation_id: int,
) -> GitHubInstallation:
    if not isinstance(data, dict):
        msg = "GitHub installation response missing account"
        raise ValueError(msg)
    account = data.get("account")
    if not isinstance(account, dict):
        msg = "GitHub installation response missing account"
        raise ValueError(msg)
    login = account.get("login")
    account_id = account.get("id")
    account_type = account.get("type")
    if not isinstance(login, str) or not login:
        msg = "GitHub installation response missing account login"
        raise ValueError(msg)
    if not isinstance(account_id, int):
        msg = "GitHub installation response missing account id"
        raise ValueError(msg)
    if not isinstance(account_type, str):
        account_type = "Organization"
    return GitHubInstallation(
        installation_id=int(data.get("id") or installation_id),
        account_login=login,
        account_id=account_id,
        account_type=account_type,
    )


async def list_app_installations(
    app_id: str,
    private_key_pem: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[GitHubInstallation]:
    app_jwt = create_app_jwt(app_id, private_key_pem)
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    items: list[GitHubInstallation] = []
    page = 1
    try:
        while True:
            response = await http.get(
                f"{GITHUB_API_BASE}/app/installations",
                headers=_app_headers(app_jwt),
                params={"page": page, "per_page": 100},
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, list):
                break
            if not data:
                break
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                installation_id = entry.get("id")
                if not isinstance(installation_id, int):
                    continue
                items.append(_parse_installation_payload(entry, installation_id))
            if len(data) < 100:
                break
            page += 1
    finally:
        if owns_client:
            await http.aclose()
    return items


async def list_installation_repositories(
    installation_token: str,
    *,
    page: int = 1,
    per_page: int = 100,
    client: httpx.AsyncClient | None = None,
) -> tuple[list[GitHubInstallationRepository], int]:
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        response = await http.get(
            f"{GITHUB_API_BASE}/installation/repositories",
            headers=_installation_headers(installation_token),
            params={"page": page, "per_page": min(per_page, 100)},
        )
        response.raise_for_status()
        data = response.json()
    finally:
        if owns_client:
            await http.aclose()
    repositories = data.get("repositories")
    total_count = int(data.get("total_count") or 0)
    if not isinstance(repositories, list):
        return [], total_count
    items: list[GitHubInstallationRepository] = []
    for repo in repositories:
        if not isinstance(repo, dict):
            continue
        full_name = repo.get("full_name")
        name = repo.get("name")
        repo_id = repo.get("id")
        if not isinstance(full_name, str) or not full_name:
            continue
        if not isinstance(name, str) or not name:
            continue
        if not isinstance(repo_id, int):
            continue
        html_url = repo.get("html_url")
        items.append(
            GitHubInstallationRepository(
                id=repo_id,
                full_name=full_name,
                name=name,
                html_url=html_url if isinstance(html_url, str) else None,
            )
        )
    return items, total_count
