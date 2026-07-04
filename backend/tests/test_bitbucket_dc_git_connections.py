from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from coreview_shared.git.models import GitConfigValidationResult

from app.repositories.teams import DEFAULT_TEAM_ID
from app.schemas.git_connection import GitConnectionCreate
from app.services.git_connections import (
    _instance_url_for_provider,
    create_git_connection,
)
from tests.helpers.git_connections import DEFAULT_CONNECTION_ID, make_connection_row


def test_instance_url_for_bitbucket_dc_strips_trailing_slash() -> None:
    assert (
        _instance_url_for_provider(
            "bitbucket-dc",
            "https://bitbucket.example.com/",
        )
        == "https://bitbucket.example.com"
    )


@pytest.mark.asyncio
async def test_create_bitbucket_dc_connection_requires_instance_url() -> None:
    conn = AsyncMock()
    with patch(
        "app.services.git_connections.TeamRepository",
    ) as team_repo_cls:
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        with pytest.raises(ValueError, match="instance_url is required"):
            await create_git_connection(
                conn,
                DEFAULT_TEAM_ID,
                GitConnectionCreate(
                    git_provider="bitbucket-dc",
                    auth_type="pat",
                    token="dc-token",
                ),
                connected_by_user_id=None,
            )


@pytest.mark.asyncio
async def test_create_bitbucket_dc_connection_rejects_oauth() -> None:
    conn = AsyncMock()
    with patch(
        "app.services.git_connections.TeamRepository",
    ) as team_repo_cls:
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        with pytest.raises(ValueError, match="only supports PAT"):
            await create_git_connection(
                conn,
                DEFAULT_TEAM_ID,
                GitConnectionCreate(
                    git_provider="bitbucket-dc",
                    auth_type="oauth",
                    token="dc-token",
                    instance_url="https://bitbucket.example.com",
                ),
                connected_by_user_id=None,
            )


@pytest.mark.asyncio
async def test_create_bitbucket_dc_connection_upserts_existing() -> None:
    conn = AsyncMock()
    existing = make_connection_row(
        id=DEFAULT_CONNECTION_ID,
        git_provider="bitbucket-dc",
        auth_type="pat",
        instance_url="https://bitbucket.example.com",
        encrypted_secrets={"token": "old-token"},
    )
    updated = make_connection_row(
        id=DEFAULT_CONNECTION_ID,
        git_provider="bitbucket-dc",
        auth_type="pat",
        instance_url="https://bitbucket.example.com",
        encrypted_secrets={"token": "new-token"},
    )
    repo_mock = AsyncMock()
    repo_mock.get_active_for_team_provider = AsyncMock(return_value=existing)
    repo_mock.update_secrets = AsyncMock(return_value=updated)
    repo_mock.create = AsyncMock()
    repo_mock.count_linked_repos = AsyncMock(return_value=0)

    provider = AsyncMock()
    provider.validate_connection = AsyncMock(
        return_value=GitConfigValidationResult(ok=True, message="ok"),
    )

    with (
        patch(
            "app.services.git_connections.TeamRepository",
        ) as team_repo_cls,
        patch(
            "app.services.git_connections.GitProviderConnectionRepository",
            return_value=repo_mock,
        ),
        patch(
            "app.services.git_connections.get_git_connection_provider",
            return_value=provider,
        ),
        patch(
            "app.services.git_connections.to_git_connection_response",
            AsyncMock(return_value={"id": str(DEFAULT_CONNECTION_ID)}),
        ),
    ):
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        await create_git_connection(
            conn,
            DEFAULT_TEAM_ID,
            GitConnectionCreate(
                git_provider="bitbucket-dc",
                auth_type="pat",
                token="new-token",
                instance_url="https://bitbucket.example.com/",
            ),
            connected_by_user_id=uuid4(),
        )

    repo_mock.create.assert_not_called()
    repo_mock.update_secrets.assert_awaited_once_with(
        DEFAULT_CONNECTION_ID,
        {"token": "new-token"},
    )


@pytest.mark.asyncio
async def test_create_bitbucket_dc_connection_creates_when_missing() -> None:
    conn = AsyncMock()
    created = make_connection_row(
        git_provider="bitbucket-dc",
        auth_type="pat",
        instance_url="https://bitbucket.example.com",
    )
    repo_mock = AsyncMock()
    repo_mock.get_active_for_team_provider = AsyncMock(return_value=None)
    repo_mock.create = AsyncMock(return_value=created)
    repo_mock.count_linked_repos = AsyncMock(return_value=0)

    provider = AsyncMock()
    provider.validate_connection = AsyncMock(
        return_value=GitConfigValidationResult(ok=True, message="ok"),
    )

    with (
        patch(
            "app.services.git_connections.TeamRepository",
        ) as team_repo_cls,
        patch(
            "app.services.git_connections.GitProviderConnectionRepository",
            return_value=repo_mock,
        ),
        patch(
            "app.services.git_connections.get_git_connection_provider",
            return_value=provider,
        ),
        patch(
            "app.services.git_connections.to_git_connection_response",
            AsyncMock(return_value={"id": str(created.id)}),
        ),
    ):
        team_repo_cls.return_value.get = AsyncMock(return_value=object())
        await create_git_connection(
            conn,
            DEFAULT_TEAM_ID,
            GitConnectionCreate(
                git_provider="bitbucket-dc",
                auth_type="pat",
                token="dc-token",
                instance_url="https://bitbucket.example.com",
            ),
            connected_by_user_id=uuid4(),
        )

    repo_mock.create.assert_awaited_once()
    repo_mock.update_secrets.assert_not_called()
