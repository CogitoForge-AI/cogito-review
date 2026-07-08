from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.git_connection_flows.ado_oauth_flow import AdoOAuthFlow
from app.services.git_connection_flows.bitbucket_oauth_flow import BitbucketOAuthFlow
from app.services.git_connection_flows.finalize import GitConnectionRevokeBlockedError
from app.services.git_connection_flows.github_app_flow import GithubAppFlow
from app.services.git_connection_flows.github_oauth_flow import GithubOAuthFlow
from app.services.git_connection_flows.gitlab_oauth_flow import GitLabOAuthFlow
from app.services.git_connection_flows.registry import revoke_connection_for_row
from app.services.git_connections import revoke_git_connection
from tests.helpers.git_connections import DEFAULT_CONNECTION_ID, make_connection_row


def _oauth_row(*, git_provider: str) -> GitProviderConnectionRow:
    now = datetime.now(tz=UTC)
    return GitProviderConnectionRow(
        id=DEFAULT_CONNECTION_ID,
        team_id=uuid4(),
        git_provider=git_provider,
        instance_url="https://gitlab.example.com"
        if git_provider == "gitlab"
        else "contoso",
        auth_type="oauth",
        external_account_id="user",
        installation_id=None,
        encrypted_secrets={
            "client_id": "client-id",
            "client_secret": "client-secret",
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "expires_at": "9999999999",
        },
        connected_by_user_id=None,
        connected_at=now,
        revoked_at=None,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_revoke_git_connection_blocks_active_linked_repos() -> None:
    connection = make_connection_row(auth_type="oauth", git_provider="gitlab")
    conn = AsyncMock()

    with (
        patch(
            "app.services.git_connections.get_active_connection_for_team",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "app.services.git_connections.GitProviderConnectionRepository.count_linked_repos",
            new=AsyncMock(return_value=1),
        ),
        patch(
            "app.services.git_connections.GitProviderConnectionRepository.count_active_linked_repos",
            new=AsyncMock(return_value=1),
        ),
    ):
        with pytest.raises(
            GitConnectionRevokeBlockedError,
            match="linked repositories",
        ):
            await revoke_git_connection(
                conn,
                connection.team_id,
                connection.id,
            )


@pytest.mark.asyncio
async def test_gitlab_oauth_flow_revoke_calls_provider_api() -> None:
    connection = _oauth_row(git_provider="gitlab")
    with patch(
        "app.services.git_connection_flows.gitlab_oauth_flow.revoke_oauth_token",
        new=AsyncMock(),
    ) as revoke:
        with patch(
            "app.services.git_connection_flows.gitlab_oauth_flow.clear_gitlab_oauth_token_cache",
        ) as clear_cache:
            outcome = await GitLabOAuthFlow().revoke_connection(connection)

    revoke.assert_awaited_once_with(
        instance_url=connection.instance_url,
        client_id="client-id",
        client_secret="client-secret",
        token="refresh-token",
    )
    clear_cache.assert_called_once_with(connection.id)
    assert outcome.warnings == ()


@pytest.mark.asyncio
async def test_github_oauth_flow_revoke_calls_provider_api() -> None:
    connection = _oauth_row(git_provider="github")
    connection = GitProviderConnectionRow(
        id=connection.id,
        team_id=connection.team_id,
        git_provider="github",
        instance_url="",
        auth_type="oauth",
        external_account_id=connection.external_account_id,
        installation_id=None,
        encrypted_secrets=connection.encrypted_secrets,
        connected_by_user_id=None,
        connected_at=connection.connected_at,
        revoked_at=None,
        created_at=connection.created_at,
        updated_at=connection.updated_at,
    )
    with patch(
        "app.services.git_connection_flows.github_oauth_flow.revoke_oauth_token",
        new=AsyncMock(),
    ) as revoke:
        with patch(
            "app.services.git_connection_flows.github_oauth_flow.clear_github_oauth_token_cache",
        ) as clear_cache:
            outcome = await GithubOAuthFlow().revoke_connection(connection)

    revoke.assert_awaited_once_with(
        client_id="client-id",
        client_secret="client-secret",
        token="refresh-token",
    )
    clear_cache.assert_called_once_with(connection.id)
    assert outcome.warnings == ()


@pytest.mark.asyncio
async def test_github_app_flow_revoke_connection_clears_installation_cache() -> None:
    connection = make_connection_row(auth_type="app", installation_id=4242)
    with patch(
        "app.services.git_connection_flows.github_app_flow.clear_installation_token_cache",
    ) as clear_cache:
        await GithubAppFlow().revoke_connection(connection)
    clear_cache.assert_called_once_with(4242)


@pytest.mark.asyncio
async def test_github_app_flow_revoke_by_installation_id_finalizes_connection() -> None:
    connection = make_connection_row(auth_type="app", installation_id=4242)
    conn = AsyncMock()
    with (
        patch(
            "app.services.git_connection_flows.github_app_flow.GitProviderConnectionRepository.get_active_by_installation_id",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            GithubAppFlow,
            "revoke_connection",
            new=AsyncMock(),
        ) as revoke_connection,
        patch(
            "app.services.git_connection_flows.github_app_flow.disable_linked_integrations",
            new=AsyncMock(),
        ) as disable_linked,
        patch(
            "app.services.git_connection_flows.github_app_flow.finalize_connection_revoke",
            new=AsyncMock(return_value=connection),
        ) as finalize,
    ):
        await GithubAppFlow().revoke_by_installation_id(conn, 4242)

    revoke_connection.assert_awaited_once_with(connection)
    disable_linked.assert_awaited_once_with(conn, connection.id)
    finalize.assert_awaited_once_with(conn, connection.id)


@pytest.mark.asyncio
async def test_ado_oauth_flow_revoke_only_clears_cache() -> None:
    connection = _oauth_row(git_provider="azure-devops")
    with patch(
        "app.services.git_connection_flows.ado_oauth_flow.clear_ado_oauth_token_cache",
    ) as clear_cache:
        await AdoOAuthFlow().revoke_connection(connection)
    clear_cache.assert_called_once_with(connection.id)


@pytest.mark.asyncio
async def test_bitbucket_oauth_flow_revoke_only_clears_cache() -> None:
    connection = _oauth_row(git_provider="bitbucket")
    connection = GitProviderConnectionRow(
        id=connection.id,
        team_id=connection.team_id,
        git_provider="bitbucket",
        instance_url="workspace",
        auth_type="oauth",
        external_account_id=connection.external_account_id,
        installation_id=None,
        encrypted_secrets=connection.encrypted_secrets,
        connected_by_user_id=None,
        connected_at=connection.connected_at,
        revoked_at=None,
        created_at=connection.created_at,
        updated_at=connection.updated_at,
    )
    with patch(
        "app.services.git_connection_flows.bitbucket_oauth_flow.clear_bitbucket_oauth_token_cache",
    ) as clear_cache:
        await BitbucketOAuthFlow().revoke_connection(connection)
    clear_cache.assert_called_once_with(connection.id)


@pytest.mark.asyncio
async def test_registry_revoke_connection_for_row_dispatches_oauth_flow() -> None:
    connection = _oauth_row(git_provider="gitlab")
    with patch(
        "app.services.git_connection_flows.registry.get_oauth_flow",
    ) as get_flow:
        flow = AsyncMock()
        get_flow.return_value = flow
        await revoke_connection_for_row(connection)
    get_flow.assert_called_once_with("gitlab")
    flow.revoke_connection.assert_awaited_once_with(connection)
