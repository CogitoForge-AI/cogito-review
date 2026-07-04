from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from coreview_shared.git.capabilities import assert_repo_credential_method
from coreview_shared.git.models import GitConfigValidationResult

from app.config import ReviewRuntimeConfig
from app.providers.factory import build_git_provider
from app.repositories.repo_integrations import RepoIntegrationRow
from app.schemas.repo_integration import RepoIntegrationCreate
from app.services.git_credentials import (
    GitAccessToken,
    map_pat_to_access_token,
    to_review_runtime_config,
)


def infer_credential_method(payload: RepoIntegrationCreate) -> str:
    has_connection = payload.connection_id is not None
    has_token = bool(payload.token.strip())
    if has_connection and has_token:
        msg = "Provide either connection_id or token, not both"
        raise ValueError(msg)
    if not has_connection and not has_token:
        msg = "Either connection_id or token is required"
        raise ValueError(msg)
    return "connection" if has_connection else "pat"


def validate_repo_create_payload(payload: RepoIntegrationCreate) -> str:
    method = infer_credential_method(payload)
    assert_repo_credential_method(payload.git_provider, method)
    if method == "pat" and not payload.repo_full_name.strip():
        msg = "repo_full_name is required for PAT repository integrations"
        raise ValueError(msg)
    return method


def _make_pat_integration_row(
    *,
    git_provider: str,
    token: str,
    repo_full_name: str,
    gitlab_base_url: str = "",
    bitbucket_dc_base_url: str = "",
    ado_organization: str = "",
    ado_project: str = "",
) -> RepoIntegrationRow:
    now = datetime.now(tz=UTC)
    return RepoIntegrationRow(
        id=uuid4(),
        team_id=uuid4(),
        connection_id=None,
        credential_method="pat",
        encrypted_token={"token": token},
        external_repo_id="",
        name="",
        git_provider=git_provider,
        repo_full_name=repo_full_name,
        llm_provider_id=None,
        github_webhook_secret="",
        system_prompt="",
        enabled=True,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_webhook_username="",
        ado_webhook_password="",
        ado_service_hook_ids=[],
        gitlab_base_url=gitlab_base_url,
        gitlab_webhook_secret="",
        bitbucket_webhook_secret="",
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_webhook_username="",
        bitbucket_dc_webhook_password="",
        created_at=now,
        updated_at=now,
    )


async def validate_pat_credentials(
    *,
    git_provider: str,
    token: str,
    repo_full_name: str,
    gitlab_base_url: str = "",
    bitbucket_dc_base_url: str = "",
    ado_organization: str = "",
    ado_project: str = "",
) -> GitConfigValidationResult:
    if not token.strip():
        return GitConfigValidationResult(
            ok=False,
            error_code="missing_credentials",
            message="PAT token is required",
            details={"provider": git_provider},
        )
    row = _make_pat_integration_row(
        git_provider=git_provider,
        token=token.strip(),
        repo_full_name=repo_full_name,
        gitlab_base_url=gitlab_base_url,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        ado_organization=ado_organization,
        ado_project=ado_project,
    )
    return await validate_pat_integration(row, repo_full_name=repo_full_name)


async def validate_pat_integration(
    integration: RepoIntegrationRow,
    *,
    repo_full_name: str | None = None,
) -> GitConfigValidationResult:
    access: GitAccessToken = map_pat_to_access_token(integration)
    runtime: ReviewRuntimeConfig = to_review_runtime_config(integration, access)
    git = build_git_provider(runtime)
    target_repo = (
        repo_full_name.strip()
        if repo_full_name is not None
        else integration.repo_full_name.strip()
    )
    return await git.validate_git_config(target_repo)
