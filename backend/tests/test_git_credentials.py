from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.git_credentials import (
    map_connection_to_credentials,
    resolve_git_credentials,
)
from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)


def test_map_connection_to_credentials_github_pat() -> None:
    connection = make_connection_row(
        auth_type="pat",
        encrypted_secrets={"token": "ghp_test"},
        installation_id=None,
    )
    credentials = map_connection_to_credentials(connection)
    assert credentials.github_token == "ghp_test"


def test_map_connection_to_credentials_bitbucket_dc_pat() -> None:
    connection = make_connection_row(
        git_provider="bitbucket-dc",
        auth_type="pat",
        instance_url="https://bitbucket.example.com",
        encrypted_secrets={"token": "dc-token"},
        installation_id=None,
    )
    credentials = map_connection_to_credentials(connection)
    assert credentials.bitbucket_dc_token == "dc-token"
    assert credentials.bitbucket_dc_base_url == "https://bitbucket.example.com"


@pytest.mark.asyncio
async def test_resolve_git_credentials_mints_github_app_token() -> None:
    integration = make_repo_integration_row(connection_id=DEFAULT_CONNECTION_ID)
    connection = make_connection_row(id=DEFAULT_CONNECTION_ID)
    with patch.object(
        GitProviderConnectionRepository,
        "get_active",
        new=AsyncMock(return_value=connection),
    ):
        with patch(
            "app.services.git_credentials.get_cached_installation_token",
            new=AsyncMock(return_value="ghs_test"),
        ):
            credentials = await resolve_git_credentials(object(), integration)
    assert credentials.github_token == "ghs_test"


@pytest.mark.asyncio
async def test_resolve_git_credentials_validates_team_and_provider() -> None:
    integration = make_repo_integration_row(connection_id=DEFAULT_CONNECTION_ID)
    connection = make_connection_row(
        id=DEFAULT_CONNECTION_ID,
        auth_type="pat",
        encrypted_secrets={"token": "ghp_test"},
        installation_id=None,
    )
    with patch.object(
        GitProviderConnectionRepository,
        "get_active",
        new=AsyncMock(return_value=connection),
    ):
        credentials = await resolve_git_credentials(object(), integration)
    assert credentials.github_token == "ghp_test"


@pytest.mark.asyncio
async def test_resolve_git_credentials_rejects_revoked_connection() -> None:
    integration = make_repo_integration_row(connection_id=uuid4())
    with patch.object(
        GitProviderConnectionRepository,
        "get_active",
        new=AsyncMock(return_value=None),
    ):
        with pytest.raises(ValueError, match="not found or revoked"):
            await resolve_git_credentials(object(), integration)


@pytest.mark.asyncio
async def test_resolve_git_credentials_rejects_cross_team() -> None:
    integration = make_repo_integration_row(team_id=uuid4())
    connection = make_connection_row(team_id=DEFAULT_TEAM_ID)
    with patch.object(
        GitProviderConnectionRepository,
        "get_active",
        new=AsyncMock(return_value=connection),
    ):
        with pytest.raises(ValueError, match="does not belong"):
            await resolve_git_credentials(object(), integration)
