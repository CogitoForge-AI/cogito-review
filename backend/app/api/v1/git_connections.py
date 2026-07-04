from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.pagination import PaginationParams
from app.auth.dependencies import get_current_user, require_team_action_dep
from app.dependencies import get_conn
from app.rbac.catalog import ActionKey
from app.repositories.users import UserRow
from app.schemas.git_connection import (
    AdoOAuthAuthorizeRequest,
    AdoOAuthAuthorizeUrlResponse,
    BitbucketOAuthAuthorizeRequest,
    BitbucketOAuthAuthorizeUrlResponse,
    GitConnectionCreate,
    GitConnectionListResponse,
    GitConnectionResponse,
    GitConnectionRevokeResponse,
    GitLabOAuthAuthorizeRequest,
    GitLabOAuthAuthorizeUrlResponse,
    RemoteRepositoryListResponse,
)
from app.services.git_connections import (
    build_ado_oauth_authorize_url,
    build_bitbucket_oauth_authorize_url,
    build_gitlab_oauth_authorize_url,
    create_git_connection,
    get_git_connection,
    list_connection_repositories,
    list_git_connections_for_team,
    revoke_git_connection,
)
from app.services.git_credential_validation import GitCredentialValidationError

router = APIRouter()


def _connection_repositories_http_error(exc: ValueError) -> HTTPException:
    message = str(exc)
    if (
        message
        in {
            "Git connection not found or revoked",
        }
        or "does not belong to this team" in message
    ):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=message,
        )
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={
            "error_code": "git_connection_repository_list_failed",
            "message": message,
            "details": {},
        },
    )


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


@router.post(
    "/gitlab/oauth/authorize-url",
    response_model=GitLabOAuthAuthorizeUrlResponse,
)
async def post_gitlab_oauth_authorize_url(
    team_id: UUID,
    payload: GitLabOAuthAuthorizeRequest,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> GitLabOAuthAuthorizeUrlResponse:
    try:
        return await build_gitlab_oauth_authorize_url(
            conn,
            team_id,
            user_id=user.id,
            instance_url=payload.instance_url,
            client_id=payload.client_id,
            client_secret=payload.client_secret,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/ado/oauth/authorize-url",
    response_model=AdoOAuthAuthorizeUrlResponse,
)
async def post_ado_oauth_authorize_url(
    team_id: UUID,
    payload: AdoOAuthAuthorizeRequest,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> AdoOAuthAuthorizeUrlResponse:
    try:
        return await build_ado_oauth_authorize_url(
            conn,
            team_id,
            user_id=user.id,
            organization=payload.organization,
            tenant_id=payload.tenant_id,
            client_id=payload.client_id,
            client_secret=payload.client_secret,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/bitbucket/oauth/authorize-url",
    response_model=BitbucketOAuthAuthorizeUrlResponse,
)
async def post_bitbucket_oauth_authorize_url(
    team_id: UUID,
    payload: BitbucketOAuthAuthorizeRequest,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> BitbucketOAuthAuthorizeUrlResponse:
    try:
        return await build_bitbucket_oauth_authorize_url(
            conn,
            team_id,
            user_id=user.id,
            workspace=payload.workspace,
            client_id=payload.client_id,
            client_secret=payload.client_secret,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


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
        raise _connection_repositories_http_error(exc) from exc
