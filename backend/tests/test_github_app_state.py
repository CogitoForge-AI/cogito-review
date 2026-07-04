from uuid import uuid4

import pytest

from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.github_app_state import (
    create_github_app_install_state,
    verify_github_app_install_state,
)


def test_github_app_install_state_round_trip() -> None:
    user_id = uuid4()
    state = create_github_app_install_state(team_id=DEFAULT_TEAM_ID, user_id=user_id)
    team_id, verified_user_id = verify_github_app_install_state(state)
    assert team_id == DEFAULT_TEAM_ID
    assert verified_user_id == user_id


def test_github_app_install_state_rejects_tampered_signature() -> None:
    user_id = uuid4()
    state = create_github_app_install_state(team_id=DEFAULT_TEAM_ID, user_id=user_id)
    token, signature = state.rsplit(".", 1)
    with pytest.raises(ValueError, match="signature"):
        verify_github_app_install_state(f"{token}.deadbeef")
