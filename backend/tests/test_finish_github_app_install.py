from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from coreview_shared.git.github_app import GitHubInstallation

from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.github_app_pending import PendingGithubAppInstall


@pytest.mark.asyncio
async def test_finish_github_app_install_links_unlinked_installation() -> None:
    user_id = uuid4()
    installation = GitHubInstallation(
        installation_id=144278562,
        account_login="magiskboy",
        account_id=1,
        account_type="User",
    )
    with patch(
        "app.services.git_connections.github_app_configured",
        return_value=True,
    ):
        with patch(
            "app.services.git_connections._active_github_app_connection",
            new=AsyncMock(return_value=None),
        ):
            with patch(
                "app.services.git_connections.get_pending_github_app_install",
                new=AsyncMock(
                    return_value=PendingGithubAppInstall(
                        team_id=DEFAULT_TEAM_ID,
                        user_id=user_id,
                    )
                ),
            ):
                with patch(
                    "app.services.git_connections.list_app_installations",
                    new=AsyncMock(return_value=[installation]),
                ):
                    with patch(
                        "app.services.git_connections.GitProviderConnectionRepository.list_active_github_installation_ids",
                        new=AsyncMock(return_value=set()),
                    ):
                        with patch(
                            "app.services.git_connections.complete_github_app_install",
                            new=AsyncMock(return_value="ok"),
                        ) as complete:
                            from app.services.git_connections import (
                                finish_github_app_install,
                            )

                            result = await finish_github_app_install(
                                object(),
                                team_id=DEFAULT_TEAM_ID,
                                connected_by_user_id=user_id,
                            )
    assert result == "ok"
    complete.assert_awaited_once()
    assert complete.await_args.kwargs == {
        "installation_id": 144278562,
        "team_id": DEFAULT_TEAM_ID,
        "connected_by_user_id": user_id,
    }
