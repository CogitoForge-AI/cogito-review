from __future__ import annotations

from uuid import UUID

from coreview_shared.git.capabilities import CredentialMethod
from coreview_shared.git.models import GitConfigValidationResult

from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.schemas.repo_integration import RepoIntegrationValidate
from app.services.git_connection_providers.registry import get_git_connection_provider
from app.services.git_credentials import get_active_connection_for_team
from app.services.repo_pat_credentials import (
    validate_pat_credentials,
    validate_pat_integration,
)


class GitCredentialValidationError(ValueError):
    def __init__(self, result: GitConfigValidationResult) -> None:
        self.result = result
        super().__init__(result.message or "Git credential validation failed")


async def validate_repo_integration_credentials(
    conn,
    *,
    integration: RepoIntegrationRow,
    repo_full_name: str | None = None,
) -> GitConfigValidationResult:
    if integration.credential_method == CredentialMethod.PAT:
        result = await validate_pat_integration(
            integration,
            repo_full_name=repo_full_name,
        )
    else:
        if integration.connection_id is None:
            msg = (
                "Git connection is required for connection-based repository integration"
            )
            raise ValueError(msg)
        connection = await get_active_connection_for_team(
            conn,
            team_id=integration.team_id,
            connection_id=integration.connection_id,
        )
        provider = get_git_connection_provider(connection)
        result = await provider.validate_connection(
            connection,
            repo_full_name=(
                repo_full_name.strip()
                if repo_full_name is not None
                else integration.repo_full_name.strip()
            ),
        )
    if not result.ok:
        raise GitCredentialValidationError(result)
    return result


async def validate_repo_integration_payload(
    conn,
    *,
    team_id: UUID,
    payload: RepoIntegrationValidate,
) -> GitConfigValidationResult:
    if payload.integration_id is not None:
        integration = await RepoIntegrationRepository(conn).get(payload.integration_id)
        if integration is None or integration.team_id != team_id:
            msg = "repo integration not found"
            raise ValueError(msg)
        return await validate_repo_integration_credentials(
            conn,
            integration=integration,
            repo_full_name=payload.repo_full_name or None,
        )

    if payload.token.strip():
        result = await validate_pat_credentials(
            git_provider=payload.git_provider or "",
            token=payload.token,
            repo_full_name=payload.repo_full_name,
            gitlab_base_url=payload.gitlab_base_url,
            bitbucket_dc_base_url=payload.bitbucket_dc_base_url,
            ado_organization=payload.ado_organization,
            ado_project=payload.ado_project,
        )
        if not result.ok:
            raise GitCredentialValidationError(result)
        return result

    if payload.connection_id is None:
        msg = "connection_id or token is required"
        raise ValueError(msg)
    connection = await get_active_connection_for_team(
        conn,
        team_id=team_id,
        connection_id=payload.connection_id,
    )
    provider = get_git_connection_provider(connection)
    result = await provider.validate_connection(
        connection,
        repo_full_name=payload.repo_full_name.strip(),
    )
    if not result.ok:
        raise GitCredentialValidationError(result)
    return result
