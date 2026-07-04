from __future__ import annotations

import pytest

from coreview_shared.git.ado_oauth import (
    build_authorize_url,
    normalize_ado_organization,
    normalize_entra_tenant_id,
)


def test_normalize_ado_organization_lowercase() -> None:
    assert normalize_ado_organization("Contoso") == "contoso"
    assert normalize_ado_organization("  Fabrikam/  ") == "fabrikam"


def test_normalize_ado_organization_from_url() -> None:
    assert normalize_ado_organization("https://dev.azure.com/MyOrg/") == "myorg"


def test_normalize_ado_organization_empty() -> None:
    assert normalize_ado_organization("") == ""
    assert normalize_ado_organization("   ") == ""


def test_normalize_entra_tenant_id_required() -> None:
    with pytest.raises(ValueError, match="tenant ID"):
        normalize_entra_tenant_id("")


def test_build_authorize_url_entra() -> None:
    url = build_authorize_url(
        tenant_id="tenant-guid",
        client_id="app-id",
        redirect_uri="http://localhost:8000/api/v1/ado/oauth/callback",
        state="signed-state",
    )
    assert url.startswith(
        "https://login.microsoftonline.com/tenant-guid/oauth2/v2.0/authorize?"
    )
    assert "client_id=app-id" in url
    assert "response_type=code" in url
    assert "offline_access" in url
    assert "499b84ac-1321-427f-aa17-267ca6975798" in url
