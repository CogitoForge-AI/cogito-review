from __future__ import annotations

import pytest

from coreview_shared.git.bitbucket_oauth import (
    BITBUCKET_AUTHORIZE_URL,
    build_authorize_url,
    normalize_bitbucket_workspace,
)


def test_normalize_bitbucket_workspace() -> None:
    assert normalize_bitbucket_workspace(" Acme-Corp ") == "acme-corp"


def test_normalize_bitbucket_workspace_rejects_empty() -> None:
    with pytest.raises(ValueError, match="workspace slug"):
        normalize_bitbucket_workspace("   ")


def test_build_authorize_url() -> None:
    url = build_authorize_url(
        client_id="oauth-key",
        redirect_uri="http://localhost:8000/api/v1/bitbucket/oauth/callback",
        state="signed-state",
    )
    assert url.startswith(f"{BITBUCKET_AUTHORIZE_URL}?")
    assert "client_id=oauth-key" in url
    assert "response_type=code" in url
    assert "state=signed-state" in url
    assert "redirect_uri=" in url
