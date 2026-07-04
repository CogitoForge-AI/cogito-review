from __future__ import annotations

from uuid import uuid4

from coreview_shared.git.ado_service_hooks import (
    build_integration_webhook_url,
    generate_webhook_basic_credentials,
)


def test_generate_webhook_basic_credentials() -> None:
    creds = generate_webhook_basic_credentials()
    assert creds.username.startswith("cogito-")
    assert creds.password


def test_build_integration_webhook_url() -> None:
    integration_id = uuid4()
    url = build_integration_webhook_url(
        integration_id,
        "https://api.example.com",
    )
    assert (
        url == f"https://api.example.com/api/v1/webhooks/azure-devops/{integration_id}"
    )
