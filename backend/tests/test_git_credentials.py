from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.git_credentials import (
    access_token_to_credentials,
    map_connection_to_access_token,
    map_pat_to_access_token,
    resolve_git_credentials,
)
from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)


@pytest.mark.asyncio
async def test_map_connection_to_access_token_github_oauth() -> None:
    connection = make_connection_row(auth_type="oauth", git_provider="github")
    with patch(
        "app.services.github_oauth_tokens.get_github_oauth_access_token",
        new=AsyncMock(return_value="gho_test"),
    ):
        access = await map_connection_to_access_token(connection)
    credentials = access_token_to_credentials(access)
    assert credentials.github_token == "gho_test"


@pytest.mark.asyncio
async def test_map_connection_to_access_token_github_app() -> None:
    connection = make_connection_row()
    with patch(
        "app.services.git_credentials.get_cached_installation_token",
        new=AsyncMock(return_value="ghs_test"),
    ):
        access = await map_connection_to_access_token(connection)
    credentials = access_token_to_credentials(access)
    assert credentials.github_token == "ghs_test"


def test_map_pat_to_access_token_github() -> None:
    integration = make_repo_integration_row(
        credential_method="pat",
        connection_id=None,
        encrypted_token={"token": "ghp_test"},
    )
    access = map_pat_to_access_token(integration)
    credentials = access_token_to_credentials(access)
    assert credentials.github_token == "ghp_test"


def test_map_pat_to_access_token_bitbucket_dc() -> None:
    integration = make_repo_integration_row(
        git_provider="bitbucket-dc",
        credential_method="pat",
        connection_id=None,
        encrypted_token={"token": "dc-token"},
        bitbucket_dc_base_url="https://bitbucket.example.com",
    )
    access = map_pat_to_access_token(integration)
    credentials = access_token_to_credentials(access)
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
async def test_resolve_git_credentials_reads_pat_from_repo() -> None:
    integration = make_repo_integration_row(
        credential_method="pat",
        connection_id=None,
        encrypted_token={"token": "ghp_test"},
    )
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
