from __future__ import annotations

import base64
import binascii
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


def create_oauth_state(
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


def verify_oauth_state(state: str, *, provider_label: str) -> tuple[UUID, UUID, str]:
    if not state or "." not in state:
        msg = f"invalid {provider_label} OAuth state"
        raise ValueError(msg)
    token, signature = state.rsplit(".", 1)
    padded = token + "=" * (-len(token) % 4)
    try:
        body = base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, binascii.Error) as exc:
        msg = f"invalid {provider_label} OAuth state"
        raise ValueError(msg) from exc
    expected = hmac.new(
        _signing_secret().encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        msg = f"invalid {provider_label} OAuth state"
        raise ValueError(msg)
    payload = json.loads(body.decode())
    if int(payload.get("exp", 0)) < int(time.time()):
        msg = f"expired {provider_label} OAuth state"
        raise ValueError(msg)
    return (
        UUID(str(payload["team_id"])),
        UUID(str(payload["user_id"])),
        str(payload["pending_key"]),
    )
