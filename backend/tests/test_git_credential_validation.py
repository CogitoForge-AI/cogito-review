from unittest.mock import AsyncMock, patch

import pytest
from coreview_shared.git.models import GitConfigValidationResult

from app.repositories.teams import DEFAULT_TEAM_ID
from app.schemas.repo_integration import RepoIntegrationValidate
from app.services.git_credential_validation import (
    GitCredentialValidationError,
    validate_repo_integration_payload,
)
from tests.helpers.git_connections import (
    DEFAULT_CONNECTION_ID,
    make_connection_row,
    make_repo_integration_row,
)


@pytest.mark.asyncio
async def test_validate_repo_integration_payload_connection_success() -> None:
    connection = make_connection_row()
    with (
        patch(
            "app.services.git_credential_validation.get_active_connection_for_team",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "app.services.git_credential_validation.get_git_connection_provider"
        ) as get_provider,
    ):
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(ok=True, message="ok")
        )
        result = await validate_repo_integration_payload(
            object(),
            team_id=DEFAULT_TEAM_ID,
            payload=RepoIntegrationValidate(
                connection_id=DEFAULT_CONNECTION_ID,
                repo_full_name="acme/app",
            ),
        )
    assert result.ok is True


@pytest.mark.asyncio
async def test_validate_repo_integration_payload_connection_raises_on_failure() -> None:
    connection = make_connection_row()
    with (
        patch(
            "app.services.git_credential_validation.get_active_connection_for_team",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "app.services.git_credential_validation.get_git_connection_provider"
        ) as get_provider,
    ):
        provider = get_provider.return_value
        provider.validate_connection = AsyncMock(
            return_value=GitConfigValidationResult(
                ok=False,
                message="bad token",
                error_code="token_expired",
            )
        )
        with pytest.raises(GitCredentialValidationError):
            await validate_repo_integration_payload(
                object(),
                team_id=DEFAULT_TEAM_ID,
                payload=RepoIntegrationValidate(
                    connection_id=DEFAULT_CONNECTION_ID,
                    repo_full_name="acme/app",
                ),
            )


@pytest.mark.asyncio
async def test_validate_repo_integration_payload_requires_connection_or_token() -> None:
    with pytest.raises(ValueError, match="connection_id or token is required"):
        await validate_repo_integration_payload(
            object(),
            team_id=DEFAULT_TEAM_ID,
            payload=RepoIntegrationValidate(repo_full_name="acme/app"),
        )


@pytest.mark.asyncio
async def test_validate_repo_integration_payload_with_integration_id() -> None:
    integration = make_repo_integration_row()
    with (
        patch(
            "app.services.git_credential_validation.RepoIntegrationRepository"
        ) as repo_cls,
        patch(
            "app.services.git_credential_validation.validate_repo_integration_credentials",
            new=AsyncMock(
                return_value=GitConfigValidationResult(ok=True, message="ok")
            ),
        ) as validate,
    ):
        repo_cls.return_value.get = AsyncMock(return_value=integration)
        result = await validate_repo_integration_payload(
            object(),
            team_id=DEFAULT_TEAM_ID,
            payload=RepoIntegrationValidate(
                integration_id=integration.id,
                repo_full_name="acme/app",
            ),
        )
    assert result.ok is True
    validate.assert_awaited_once()
