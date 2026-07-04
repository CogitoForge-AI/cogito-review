from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from uuid import UUID

from coreview_shared.git.ado_oauth import refresh_access_token

from app.repositories.git_provider_connections import (
    GitProviderConnectionRepository,
    GitProviderConnectionRow,
)

logger = logging.getLogger(__name__)

TOKEN_REFRESH_BUFFER_SECONDS = 300


@dataclass
class _CachedAdoOAuthToken:
    token: str
    expires_at: int


_cache: dict[UUID, _CachedAdoOAuthToken] = {}
_locks: dict[UUID, asyncio.Lock] = {}
_global_lock = asyncio.Lock()


def _is_cache_valid(entry: _CachedAdoOAuthToken) -> bool:
    return entry.expires_at - TOKEN_REFRESH_BUFFER_SECONDS > int(time.time())


def _oauth_secrets(connection: GitProviderConnectionRow) -> dict[str, str]:
    return connection.decrypted_secrets()


async def get_ado_oauth_access_token(
    conn,
    connection: GitProviderConnectionRow,
) -> str:
    if connection.git_provider != "azure-devops" or connection.auth_type != "oauth":
        msg = "Connection is not an Azure DevOps OAuth connection"
        raise ValueError(msg)

    cached = _cache.get(connection.id)
    if cached is not None and _is_cache_valid(cached):
        return cached.token

    async with _global_lock:
        if connection.id not in _locks:
            _locks[connection.id] = asyncio.Lock()
        lock = _locks[connection.id]

    async with lock:
        cached = _cache.get(connection.id)
        if cached is not None and _is_cache_valid(cached):
            return cached.token

        secrets = _oauth_secrets(connection)
        access_token = secrets.get("access_token", "")
        expires_at_raw = secrets.get("expires_at", "")
        try:
            expires_at = int(expires_at_raw)
        except ValueError:
            expires_at = 0

        token_fresh = access_token and expires_at - TOKEN_REFRESH_BUFFER_SECONDS > int(
            time.time()
        )
        if token_fresh:
            _cache[connection.id] = _CachedAdoOAuthToken(
                token=access_token,
                expires_at=expires_at,
            )
            return access_token

        client_id = secrets.get("client_id", "")
        client_secret = secrets.get("client_secret", "")
        tenant_id = secrets.get("tenant_id", "")
        refresh_token = secrets.get("refresh_token", "")
        if not client_id or not client_secret or not refresh_token or not tenant_id:
            msg = "Azure DevOps OAuth connection is missing credentials"
            raise ValueError(msg)

        tokens = await refresh_access_token(
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret,
            refresh_token=refresh_token,
        )
        updated_secrets = {
            **secrets,
            "access_token": tokens.access_token,
            "refresh_token": tokens.refresh_token,
            "expires_at": str(tokens.expires_at),
        }
        if conn is not None:
            repo = GitProviderConnectionRepository(conn)
            row = await repo.update_secrets(connection.id, updated_secrets)
            if row is None:
                msg = "Failed to persist refreshed Azure DevOps OAuth token"
                raise ValueError(msg)

        _cache[connection.id] = _CachedAdoOAuthToken(
            token=tokens.access_token,
            expires_at=tokens.expires_at,
        )
        logger.debug(
            "Refreshed Azure DevOps OAuth token for connection %s",
            connection.id,
        )
        return tokens.access_token


def clear_ado_oauth_token_cache(connection_id: UUID | None = None) -> None:
    if connection_id is None:
        _cache.clear()
        return
    _cache.pop(connection_id, None)


def prime_ado_oauth_token_cache(
    connection_id: UUID,
    *,
    access_token: str,
    expires_at: int,
) -> None:
    _cache[connection_id] = _CachedAdoOAuthToken(
        token=access_token,
        expires_at=expires_at,
    )
