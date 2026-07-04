from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from coreview_shared.git.github_app import create_installation_access_token

from app.database import run_with_connection
from app.services.system_settings import load_github_app_credentials

logger = logging.getLogger(__name__)

TOKEN_REFRESH_BUFFER = timedelta(minutes=5)


@dataclass
class _CachedInstallationToken:
    token: str
    expires_at: datetime


_cache: dict[int, _CachedInstallationToken] = {}
_locks: dict[int, asyncio.Lock] = {}
_global_lock = asyncio.Lock()


def _is_cache_valid(entry: _CachedInstallationToken) -> bool:
    now = datetime.now(tz=UTC)
    return entry.expires_at - TOKEN_REFRESH_BUFFER > now


async def get_cached_installation_token(installation_id: int | None) -> str:
    if installation_id is None:
        msg = "GitHub App connection is missing installation_id"
        raise ValueError(msg)

    cached = _cache.get(installation_id)
    if cached is not None and _is_cache_valid(cached):
        return cached.token

    async with _global_lock:
        if installation_id not in _locks:
            _locks[installation_id] = asyncio.Lock()
        lock = _locks[installation_id]

    async with lock:
        cached = _cache.get(installation_id)
        if cached is not None and _is_cache_valid(cached):
            return cached.token

        credentials = await run_with_connection(load_github_app_credentials)
        app_id = credentials.github_app_id.strip()
        private_key = credentials.github_app_private_key.strip()
        if not app_id or not private_key:
            msg = "GitHub App is not configured on the server"
            raise ValueError(msg)

        result = await create_installation_access_token(
            app_id,
            private_key,
            installation_id,
        )
        expires_at = result.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        _cache[installation_id] = _CachedInstallationToken(
            token=result.token,
            expires_at=expires_at,
        )
        logger.debug(
            "Minted GitHub installation token for installation %s",
            installation_id,
        )
        return result.token


def clear_installation_token_cache(installation_id: int | None = None) -> None:
    if installation_id is None:
        _cache.clear()
        return
    _cache.pop(installation_id, None)
