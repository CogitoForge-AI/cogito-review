from unittest.mock import AsyncMock, patch

import pytest

from app.services.git_connection_providers.gitlab_oauth import (
    GitLabOAuthGitConnectionProvider,
)
from app.services.git_connections import list_connection_repositories
from tests.helpers.git_connections import DEFAULT_CONNECTION_ID, make_connection_row


@pytest.mark.asyncio
async def test_list_connection_repositories_propagates_gitlab_oauth_errors() -> None:
    connection = make_connection_row(
        git_provider="gitlab",
        auth_type="oauth",
        id=DEFAULT_CONNECTION_ID,
    )
    conn = AsyncMock()
    with (
        patch(
            "app.services.git_connections.get_active_connection_for_team",
            AsyncMock(return_value=connection),
        ),
        patch(
            "app.services.git_connections.get_git_connection_provider",
        ) as get_provider,
    ):
        provider = get_provider.return_value
        provider.list_repositories = AsyncMock(
            side_effect=ValueError("GitLab OAuth connection is missing credentials"),
        )
        with pytest.raises(ValueError, match="missing credentials"):
            await list_connection_repositories(
                conn,
                connection.team_id,
                connection.id,
                limit=50,
                offset=0,
            )
        provider.list_repositories.assert_awaited_once()
        assert provider.list_repositories.await_args.kwargs["conn"] is conn


@pytest.mark.asyncio
async def test_gitlab_oauth_list_repositories_passes_conn_to_token_lookup() -> None:
    connection = make_connection_row(git_provider="gitlab", auth_type="oauth")
    conn = AsyncMock()
    provider = GitLabOAuthGitConnectionProvider()
    with (
        patch(
            "app.services.git_connection_providers.gitlab_oauth.get_gitlab_oauth_access_token",
            AsyncMock(return_value="oauth-token"),
        ) as token_mock,
        patch(
            "app.services.git_connection_providers.gitlab_oauth.list_gitlab_repos",
            AsyncMock(return_value=([], 0)),
        ),
    ):
        await provider.list_repositories(connection, conn=conn)
    token_mock.assert_awaited_once_with(conn, connection)
