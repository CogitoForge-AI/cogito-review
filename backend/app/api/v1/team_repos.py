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
from app.services.git_credential_validation import (
    GitCredentialValidationError,
    merge_create_with_current_for_validation,
    validate_git_credentials_for_integration,
)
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
    current = None
    if payload.integration_id is not None:
        row = await RepoIntegrationRepository(conn).get(payload.integration_id)
        if row is None or row.team_id != team_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
            )
        current = row

    if current is not None:
        runtime = merge_create_with_current_for_validation(current, payload)
        from app.providers.factory import build_git_provider

        git = build_git_provider(runtime)
        repo_full_name = (
            payload.repo_full_name.strip() or current.repo_full_name.strip()
        )
        result = await git.validate_git_config(repo_full_name)
        if not result.ok:
            raise GitCredentialValidationError(result)
    else:
        result = await validate_git_credentials_for_integration(payload=payload)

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
