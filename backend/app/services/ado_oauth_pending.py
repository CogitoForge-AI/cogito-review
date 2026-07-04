from __future__ import annotations

import json
import secrets

import redis.asyncio as redis

from app.config import get_code_review_settings

PENDING_PREFIX = "cogito:ado-oauth-pending:"
PENDING_TTL_SECONDS = 900


def _redis_client() -> redis.Redis:
    settings = get_code_review_settings()
    return redis.from_url(settings.celery_broker_url, decode_responses=True)


def new_pending_key() -> str:
    return secrets.token_urlsafe(24)


async def store_pending_ado_oauth(
    *,
    pending_key: str,
    organization: str,
    tenant_id: str,
    client_id: str,
    client_secret: str,
) -> None:
    payload = json.dumps(
        {
            "organization": organization,
            "tenant_id": tenant_id,
            "client_id": client_id,
            "client_secret": client_secret,
        },
        separators=(",", ":"),
    )
    client = _redis_client()
    try:
        await client.setex(
            f"{PENDING_PREFIX}{pending_key}",
            PENDING_TTL_SECONDS,
            payload,
        )
    finally:
        await client.aclose()


async def consume_pending_ado_oauth(
    pending_key: str,
) -> dict[str, str] | None:
    client = _redis_client()
    try:
        raw = await client.get(f"{PENDING_PREFIX}{pending_key}")
        if raw:
            await client.delete(f"{PENDING_PREFIX}{pending_key}")
    finally:
        await client.aclose()
    if not raw:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict):
        return None
    organization = data.get("organization")
    tenant_id = data.get("tenant_id")
    client_id = data.get("client_id")
    client_secret = data.get("client_secret")
    if not all(
        isinstance(value, str)
        for value in (organization, tenant_id, client_id, client_secret)
    ):
        return None
    return {
        "organization": organization,
        "tenant_id": tenant_id,
        "client_id": client_id,
        "client_secret": client_secret,
    }
