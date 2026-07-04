import json
from datetime import UTC, datetime
from uuid import uuid4

from app.repositories.git_provider_connections import (
    _parse_encrypted_secrets,
    _row_to_connection,
)


def test_parse_encrypted_secrets_accepts_dict() -> None:
    assert _parse_encrypted_secrets({"token": "abc"}) == {"token": "abc"}


def test_parse_encrypted_secrets_accepts_json_string() -> None:
    raw = json.dumps({"token": "abc", "refresh_token": "xyz"})
    assert _parse_encrypted_secrets(raw) == {
        "token": "abc",
        "refresh_token": "xyz",
    }


def test_parse_encrypted_secrets_rejects_invalid_json_string() -> None:
    assert _parse_encrypted_secrets("{not-json") == {}


def test_row_to_connection_parses_json_string_secrets() -> None:
    now = datetime.now(UTC)
    connection_id = uuid4()
    team_id = uuid4()
    encrypted = json.dumps({"access_token": "encrypted-value"})
    row = {
        "id": connection_id,
        "team_id": team_id,
        "git_provider": "gitlab",
        "instance_url": "",
        "auth_type": "oauth",
        "external_account_id": "alice",
        "installation_id": None,
        "encrypted_secrets": encrypted,
        "connected_by_user_id": None,
        "connected_at": now,
        "revoked_at": None,
        "created_at": now,
        "updated_at": now,
    }
    connection = _row_to_connection(row)
    assert connection.encrypted_secrets == {"access_token": "encrypted-value"}
