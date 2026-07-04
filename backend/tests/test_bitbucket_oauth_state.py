from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.bitbucket_oauth_state import (
    create_bitbucket_oauth_state,
    verify_bitbucket_oauth_state,
)


@pytest.fixture(autouse=True)
def _session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COGITO_REVIEW_SESSION_SECRET", "test-session-secret")


def test_bitbucket_oauth_state_round_trip() -> None:
    team_id = uuid4()
    user_id = uuid4()
    state = create_bitbucket_oauth_state(
        team_id=team_id,
        user_id=user_id,
        pending_key="pending-key",
    )
    parsed_team, parsed_user, pending_key = verify_bitbucket_oauth_state(state)
    assert parsed_team == team_id
    assert parsed_user == user_id
    assert pending_key == "pending-key"


def test_bitbucket_oauth_state_rejects_expired() -> None:
    team_id = uuid4()
    user_id = uuid4()
    state = create_bitbucket_oauth_state(
        team_id=team_id,
        user_id=user_id,
        pending_key="pending-key",
        ttl_seconds=-1,
    )
    with pytest.raises(ValueError, match="expired"):
        verify_bitbucket_oauth_state(state)
