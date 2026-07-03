from __future__ import annotations

import json
from dataclasses import dataclass
from uuid import UUID

import redis.asyncio as redis

from app.config import get_code_review_settings

PENDING_PREFIX = "cogito:github-app-pending:"
PENDING_TTL_SECONDS = 900


@dataclass(frozen=True, slots=True)
class PendingGithubAppInstall:
    team_id: UUID
    user_id: UUID


def _redis_client() -> redis.Redis:
    settings = get_code_review_settings()
    return redis.from_url(settings.celery_broker_url, decode_responses=True)


def _pending_key(team_id: UUID) -> str:
    return f"{PENDING_PREFIX}{team_id}"


async def store_pending_github_app_install(
    *,
    team_id: UUID,
    user_id: UUID,
) -> None:
    payload = json.dumps(
        {"team_id": str(team_id), "user_id": str(user_id)},
        separators=(",", ":"),
    )
    client = _redis_client()
    try:
        await client.setex(_pending_key(team_id), PENDING_TTL_SECONDS, payload)
        await client.setex(f"{PENDING_PREFIX}last", PENDING_TTL_SECONDS, payload)
    finally:
        await client.aclose()


async def get_pending_github_app_install(
    team_id: UUID,
) -> PendingGithubAppInstall | None:
    client = _redis_client()
    try:
        raw = await client.get(_pending_key(team_id))
    finally:
        await client.aclose()
    return _parse_pending(raw)


async def consume_pending_github_app_install() -> PendingGithubAppInstall | None:
    client = _redis_client()
    try:
        raw = await client.get(f"{PENDING_PREFIX}last")
        if raw:
            await client.delete(f"{PENDING_PREFIX}last")
    finally:
        await client.aclose()
    pending = _parse_pending(raw)
    if pending is None:
        return None
    client = _redis_client()
    try:
        await client.delete(_pending_key(pending.team_id))
    finally:
        await client.aclose()
    return pending


def _parse_pending(raw: str | None) -> PendingGithubAppInstall | None:
    if not raw:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict):
        return None
    team_raw = data.get("team_id")
    user_raw = data.get("user_id")
    if not isinstance(team_raw, str) or not isinstance(user_raw, str):
        return None
    return PendingGithubAppInstall(team_id=UUID(team_raw), user_id=UUID(user_raw))
