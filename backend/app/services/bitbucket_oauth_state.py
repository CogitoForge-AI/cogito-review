from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from uuid import UUID

from app.config import get_code_review_settings


def _signing_secret() -> str:
    secret = get_code_review_settings().session_secret.strip()
    if not secret:
        msg = "session secret is not configured"
        raise ValueError(msg)
    return secret


def create_bitbucket_oauth_state(
    *,
    team_id: UUID,
    user_id: UUID,
    pending_key: str,
    ttl_seconds: int = 900,
) -> str:
    payload = {
        "team_id": str(team_id),
        "user_id": str(user_id),
        "pending_key": pending_key,
        "nonce": secrets.token_urlsafe(16),
        "exp": int(time.time()) + ttl_seconds,
    }
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    signature = hmac.new(
        _signing_secret().encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    token = base64.urlsafe_b64encode(body).decode("ascii").rstrip("=")
    return f"{token}.{signature}"


def verify_bitbucket_oauth_state(state: str) -> tuple[UUID, UUID, str]:
    if not state or "." not in state:
        msg = "invalid Bitbucket OAuth state"
        raise ValueError(msg)
    token, signature = state.rsplit(".", 1)
    padding = "=" * (-len(token) % 4)
    body = base64.urlsafe_b64decode(token + padding)
    expected = hmac.new(
        _signing_secret().encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        msg = "invalid Bitbucket OAuth state signature"
        raise ValueError(msg)
    payload = json.loads(body.decode("utf-8"))
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        msg = "Bitbucket OAuth state expired"
        raise ValueError(msg)
    team_raw = payload.get("team_id")
    user_raw = payload.get("user_id")
    pending_key = payload.get("pending_key")
    if (
        not isinstance(team_raw, str)
        or not isinstance(user_raw, str)
        or not isinstance(pending_key, str)
        or not pending_key
    ):
        msg = "invalid Bitbucket OAuth state payload"
        raise ValueError(msg)
    return UUID(team_raw), UUID(user_raw), pending_key
