from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from coreview_shared.git.github_app import GitHubInstallation

from app.repositories.teams import DEFAULT_TEAM_ID
from app.services.github_app_pending import PendingGithubAppInstall
from app.services.system_settings import GithubAppCredentials


@pytest.mark.asyncio
async def test_finish_github_app_install_links_unlinked_installation() -> None:
    user_id = uuid4()
    installation = GitHubInstallation(
        installation_id=144278562,
        account_login="magiskboy",
        account_id=1,
        account_type="User",
    )
    credentials = GithubAppCredentials(
        github_app_id="1",
        github_app_slug="cogito-review",
        github_app_private_key="key",
        github_app_webhook_secret="secret",
    )
    flow = patch.object(
        __import__(
            "app.services.git_connection_flows.github_app_flow",
            fromlist=["GithubAppFlow"],
        ).GithubAppFlow,
        "is_configured",
        new=AsyncMock(return_value=True),
    )
    load_credentials = patch(
        "app.services.git_connection_flows.github_app_flow.load_github_app_credentials",
        new=AsyncMock(return_value=credentials),
    )
    active = patch(
        "app.services.git_connection_flows.github_app_flow.GithubAppFlow._active_connection",
        new=AsyncMock(return_value=None),
    )
    pending = patch(
        "app.services.git_connection_flows.github_app_flow.get_pending_github_app_install",
        new=AsyncMock(
            return_value=PendingGithubAppInstall(
                team_id=DEFAULT_TEAM_ID,
                user_id=user_id,
            )
        ),
    )
    list_installs = patch(
        "app.services.git_connection_flows.github_app_flow.list_app_installations",
        new=AsyncMock(return_value=[installation]),
    )
    linked_ids = patch(
        "app.services.git_connection_flows.github_app_flow.GitProviderConnectionRepository.list_active_github_installation_ids",
        new=AsyncMock(return_value=set()),
    )
    complete = patch(
        "app.services.git_connection_flows.github_app_flow.GithubAppFlow.complete_install",
        new=AsyncMock(return_value="ok"),
    )
    with (
        flow,
        load_credentials,
        active,
        pending,
        list_installs,
        linked_ids,
        complete as complete_mock,
    ):
        from app.services.git_connections import finish_github_app_install

        result = await finish_github_app_install(
            object(),
            team_id=DEFAULT_TEAM_ID,
            connected_by_user_id=user_id,
        )
    assert result == "ok"
    complete_mock.assert_awaited_once()
    assert complete_mock.await_args.kwargs == {
        "installation_id": 144278562,
        "team_id": DEFAULT_TEAM_ID,
        "connected_by_user_id": user_id,
    }
