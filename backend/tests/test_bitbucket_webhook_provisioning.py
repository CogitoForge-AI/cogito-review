from __future__ import annotations

from app.services.bitbucket_webhook_provisioning import (
    BITBUCKET_WEBHOOK_EVENTS,
    bitbucket_oauth_webhook_auto_provision_enabled,
)
from tests.helpers.git_connections import make_connection_row


def test_bitbucket_webhook_events_include_analytics() -> None:
    assert "pullrequest:created" in BITBUCKET_WEBHOOK_EVENTS
    assert "pullrequest:updated" in BITBUCKET_WEBHOOK_EVENTS
    assert "pullrequest:comment_created" in BITBUCKET_WEBHOOK_EVENTS


def test_bitbucket_oauth_webhook_auto_provision_enabled() -> None:
    oauth_row = make_connection_row(git_provider="bitbucket", auth_type="oauth")
    pat_row = make_connection_row(git_provider="bitbucket", auth_type="pat")
    assert bitbucket_oauth_webhook_auto_provision_enabled(oauth_row) is True
    assert bitbucket_oauth_webhook_auto_provision_enabled(pat_row) is False
