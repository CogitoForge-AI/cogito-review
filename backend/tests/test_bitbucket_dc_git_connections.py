from __future__ import annotations

from app.services.git_connections import _instance_url_for_provider


def test_instance_url_for_bitbucket_dc_strips_trailing_slash() -> None:
    assert (
        _instance_url_for_provider(
            "bitbucket-dc",
            "https://bitbucket.example.com/",
        )
        == "https://bitbucket.example.com"
    )
