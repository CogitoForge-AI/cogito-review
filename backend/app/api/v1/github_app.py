from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse

from app.api.v1.git_connections import router as git_connections_router
from app.auth.dependencies import get_current_user, require_team_action_dep
from app.dependencies import get_conn
from app.rbac.catalog import ActionKey
from app.repositories.users import UserRow
from app.schemas.git_connection import (
    GitConnectionResponse,
    GitHubAppInstallUrlResponse,
    GitHubAppStatusResponse,
)
from app.services.git_connections import (
    build_github_app_install_url,
    complete_github_app_install,
    finish_github_app_install,
    get_github_app_status,
)
from app.services.git_credential_validation import GitCredentialValidationError
from app.services.github_app_state import verify_github_app_install_state
from app.services.system_settings import ensure_organization_settings

router = APIRouter()


@router.get("/status", response_model=GitHubAppStatusResponse)
async def get_github_app_configuration_status(
    conn: asyncpg.Connection = Depends(get_conn),
) -> GitHubAppStatusResponse:
    return await get_github_app_status(conn)


@git_connections_router.get(
    "/github/install-url",
    response_model=GitHubAppInstallUrlResponse,
)
async def get_github_app_install_url(
    team_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> GitHubAppInstallUrlResponse:
    try:
        return await build_github_app_install_url(
            conn,
            team_id,
            user_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@git_connections_router.post(
    "/github/finish-install",
    response_model=GitConnectionResponse,
)
async def finish_github_app_installation(
    team_id: UUID,
    conn: asyncpg.Connection = Depends(get_conn),
    user: UserRow = Depends(get_current_user),
    _user=Depends(require_team_action_dep(ActionKey.GIT_CONNECTION_MANAGE)),
) -> GitConnectionResponse:
    try:
        return await finish_github_app_install(
            conn,
            team_id=team_id,
            connected_by_user_id=user.id,
        )
    except GitCredentialValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.result.message or "GitHub App connection validation failed",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/callback")
async def github_app_callback(
    installation_id: int = Query(..., ge=1),
    state: str = Query(..., min_length=1),
    setup_action: str | None = Query(None),
    conn: asyncpg.Connection = Depends(get_conn),
) -> RedirectResponse:
    del setup_action
    team_id: UUID | None = None
    try:
        team_id, user_id = verify_github_app_install_state(state)
        await complete_github_app_install(
            conn,
            installation_id=installation_id,
            team_id=team_id,
            connected_by_user_id=user_id,
        )
    except GitCredentialValidationError as exc:
        org = await ensure_organization_settings(conn)
        frontend = org.frontend_url.rstrip("/")
        message = exc.result.message or "GitHub App connection validation failed"
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=(f"{frontend}{team_path}?tab=git-connections&github_error={message}"),
            status_code=status.HTTP_302_FOUND,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    org = await ensure_organization_settings(conn)
    frontend = org.frontend_url.rstrip("/")
    return RedirectResponse(
        url=f"{frontend}/teams/{team_id}?tab=git-connections&connected=github",
        status_code=status.HTTP_302_FOUND,
    )
