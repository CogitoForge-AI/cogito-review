import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth.dependencies import require_org_action_dep
from app.dependencies import get_conn
from app.middleware.cors import set_runtime_cors_origins
from app.rbac.catalog import ActionKey
from app.schemas.system_settings import (
    SystemGithubAppUpdate,
    SystemSettingsResponse,
    SystemSettingsUpdate,
)
from app.services.system_settings import (
    get_system_settings_response,
    update_system_settings,
    upsert_github_app_settings,
)

router = APIRouter()


@router.get("", response_model=SystemSettingsResponse)
async def get_system_settings(
    conn: asyncpg.Connection = Depends(get_conn),
    _auth=Depends(require_org_action_dep(ActionKey.SETTINGS_SYSTEM_READ)),
) -> SystemSettingsResponse:
    return await get_system_settings_response(conn)


@router.put("", response_model=SystemSettingsResponse)
async def put_system_settings(
    payload: SystemSettingsUpdate,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    _admin=Depends(require_org_action_dep(ActionKey.SETTINGS_SYSTEM_UPDATE)),
) -> SystemSettingsResponse:
    response = await update_system_settings(conn, payload)
    if payload.cors_origins is not None:
        request.app.state.cors_origins = set_runtime_cors_origins(payload.cors_origins)
    return response


@router.put("/github-app", response_model=SystemSettingsResponse)
async def put_github_app_settings(
    payload: SystemGithubAppUpdate,
    conn: asyncpg.Connection = Depends(get_conn),
    _admin=Depends(require_org_action_dep(ActionKey.SETTINGS_SYSTEM_UPDATE)),
) -> SystemSettingsResponse:
    try:
        return await upsert_github_app_settings(conn, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
