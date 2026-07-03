from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.pagination import PaginationParams
from app.auth.dependencies import get_current_user, require_team_action_dep
from app.dependencies import get_conn
from app.rbac.catalog import ActionKey
from app.repositories.users import UserRow
from app.schemas.git_connection import (
    GitConnectionCreate,
    GitConnectionListResponse,
    GitConnectionResponse,
    GitConnectionRevokeResponse,
    RemoteRepositoryListResponse,
)
from app.services.git_connections import (
    create_git_connection,
    get_git_connection,
    list_connection_repositories,
    list_git_connections_for_team,
    revoke_git_connection,
)
from app.services.git_credential_validation import GitCredentialValidationError

router = APIRouter()


@router.get("", response_model=GitConnectionListResponse)
async def get_git_connections(
    team_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_READ)),
) -> GitConnectionListResponse:
    try:
        return await list_git_connections_for_team(conn, team_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.get("/{connection_id}", response_model=GitConnectionResponse)
async def get_git_connection_by_id(
    team_id: UUID,
    connection_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_READ)),
) -> GitConnectionResponse:
    try:
        return await get_git_connection(conn, team_id, connection_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post(
    "",
    response_model=GitConnectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_git_connection(
    team_id: UUID,
    payload: GitConnectionCreate,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> GitConnectionResponse:
    try:
        return await create_git_connection(
            conn,
            team_id,
            payload,
            connected_by_user_id=user.id,
        )
    except GitCredentialValidationError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{connection_id}/revoke", response_model=GitConnectionRevokeResponse)
async def post_revoke_git_connection(
    team_id: UUID,
    connection_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> GitConnectionRevokeResponse:
    try:
        return await revoke_git_connection(conn, team_id, connection_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get(
    "/{connection_id}/repositories",
    response_model=RemoteRepositoryListResponse,
)
async def get_connection_repositories(
    team_id: UUID,
    connection_id: UUID,
    q: str | None = Query(None, max_length=200),
    pagination: PaginationParams = Depends(),
    conn: asyncpg.Connection = Depends(get_conn),
    _user=Depends(require_team_action_dep(ActionKey.REPO_CREATE)),
) -> RemoteRepositoryListResponse:
    try:
        return await list_connection_repositories(
            conn,
            team_id,
            connection_id,
            search=(q or "").strip(),
            limit=pagination.limit,
            offset=pagination.offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
