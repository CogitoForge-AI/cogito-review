from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.pagination import PaginationParams
from app.auth.dependencies import require_team_action_dep
from app.dependencies import get_conn
from app.rbac.catalog import ActionKey
from app.repositories.repo_integrations import RepoIntegrationRepository
from app.schemas.repo_integration import (
    GitConfigValidationResponse,
    RepoIntegrationCreate,
    RepoIntegrationListResponse,
    RepoIntegrationResponse,
    RepoIntegrationUpdate,
    RepoIntegrationValidate,
)
from app.services.bitbucket_webhook_provisioning import BitbucketWebhookProvisionError
from app.services.git_credential_validation import (
    GitCredentialValidationError,
    validate_repo_integration_payload,
)
from app.services.gitlab_webhook_provisioning import GitLabWebhookProvisionError
from app.services.repo_integrations import (
    create_repo_integration,
    delete_repo_integration,
    get_repo_integration,
    list_repo_integrations_for_team_paginated,
    update_repo_integration,
)

router = APIRouter()


@router.post(
    "/validate-credentials",
    response_model=GitConfigValidationResponse,
)
async def validate_repo_credentials(
    team_id: UUID,
    payload: RepoIntegrationValidate,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_CONFIGURE_CREDENTIALS)),
) -> GitConfigValidationResponse:
    if payload.integration_id is not None:
        row = await RepoIntegrationRepository(conn).get(payload.integration_id)
        if row is None or row.team_id != team_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
            )

    try:
        result = await validate_repo_integration_payload(
            conn,
            team_id=team_id,
            payload=payload,
        )
    except GitCredentialValidationError:
        raise
    except GitLabWebhookProvisionError:
        raise
    except BitbucketWebhookProvisionError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return GitConfigValidationResponse(
        ok=True,
        message=result.message or "Connection successful.",
        details=result.details,
    )


@router.get("", response_model=RepoIntegrationListResponse)
async def get_repos(
    team_id: UUID,
    q: str | None = Query(None, max_length=200),
    enabled: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_READ)),
) -> RepoIntegrationListResponse:
    try:
        return await list_repo_integrations_for_team_paginated(
            conn,
            team_id,
            search=q,
            enabled=enabled,
            limit=pagination.limit,
            offset=pagination.offset,
        )
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.post(
    "",
    response_model=RepoIntegrationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_repo(
    team_id: UUID,
    payload: RepoIntegrationCreate,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_CREATE)),
) -> RepoIntegrationResponse:
    try:
        return await create_repo_integration(conn, team_id, payload)
    except GitCredentialValidationError:
        raise
    except GitLabWebhookProvisionError:
        raise
    except BitbucketWebhookProvisionError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{integration_id}", response_model=RepoIntegrationResponse)
async def get_repo(
    team_id: UUID,
    integration_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_READ)),
) -> RepoIntegrationResponse:
    try:
        row = await get_repo_integration(conn, integration_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if row.team_id != team_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return row


@router.put("/{integration_id}", response_model=RepoIntegrationResponse)
async def put_repo(
    team_id: UUID,
    integration_id: UUID,
    payload: RepoIntegrationUpdate,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_UPDATE)),
) -> RepoIntegrationResponse:
    try:
        row = await get_repo_integration(conn, integration_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if row.team_id != team_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    try:
        return await update_repo_integration(conn, integration_id, payload)
    except GitCredentialValidationError:
        raise
    except GitLabWebhookProvisionError:
        raise
    except BitbucketWebhookProvisionError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repo(
    team_id: UUID,
    integration_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_DELETE)),
) -> None:
    try:
        row = await get_repo_integration(conn, integration_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if row.team_id != team_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    await delete_repo_integration(conn, integration_id)
