from urllib.parse import quote
from uuid import UUID

import asyncpg
from coreview_shared.git.ado_oauth import AdoOAuthError
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import RedirectResponse

from app.dependencies import get_conn
from app.schemas.git_connection import (
    AdoOAuthRedirectUriResponse,
    AdoWebhookProvisionStatusResponse,
)
from app.services.git_connection_flows.oauth_state import verify_oauth_state
from app.services.git_connections import complete_ado_oauth_connection
from app.services.git_credential_validation import GitCredentialValidationError
from app.services.public_urls import gitlab_webhook_base_url, public_api_base_url
from app.services.system_settings import ensure_organization_settings

router = APIRouter()


@router.get("/redirect-uri", response_model=AdoOAuthRedirectUriResponse)
async def get_ado_oauth_redirect_uri(
    conn: asyncpg.Connection = Depends(get_conn),
) -> AdoOAuthRedirectUriResponse:
    org = await ensure_organization_settings(conn)
    redirect_uri = f"{public_api_base_url(org)}/api/v1/ado/oauth/callback"
    return AdoOAuthRedirectUriResponse(redirect_uri=redirect_uri)


@router.get(
    "/webhook-provision-status",
    response_model=AdoWebhookProvisionStatusResponse,
)
async def get_ado_webhook_provision_status(
    conn: asyncpg.Connection = Depends(get_conn),
) -> AdoWebhookProvisionStatusResponse:
    org = await ensure_organization_settings(conn)
    return AdoWebhookProvisionStatusResponse(
        auto_provision_available=True,
        public_api_base_url=gitlab_webhook_base_url(org),
    )


@router.get("/callback")
async def ado_oauth_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    conn: asyncpg.Connection = Depends(get_conn),
) -> RedirectResponse:
    org = await ensure_organization_settings(conn)
    frontend = org.frontend_url.rstrip("/")
    team_id: UUID | None = None
    if not code or not state:
        return RedirectResponse(
            url=f"{frontend}?tab=git-connections&ado_error=Missing+OAuth+code+or+state",
            status_code=status.HTTP_302_FOUND,
        )
    try:
        team_id, _, _ = verify_oauth_state(state, provider_label="Azure DevOps")
        await complete_ado_oauth_connection(conn, code=code, state=state)
    except AdoOAuthError as exc:
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=f"{frontend}{team_path}?tab=git-connections&ado_error={quote(str(exc))}",
            status_code=status.HTTP_302_FOUND,
        )
    except GitCredentialValidationError as exc:
        message = quote(
            exc.result.message or "Azure DevOps OAuth connection validation failed"
        )
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=f"{frontend}{team_path}?tab=git-connections&ado_error={message}",
            status_code=status.HTTP_302_FOUND,
        )
    except ValueError as exc:
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=f"{frontend}{team_path}?tab=git-connections&ado_error={quote(str(exc))}",
            status_code=status.HTTP_302_FOUND,
        )

    return RedirectResponse(
        url=f"{frontend}/teams/{team_id}?tab=git-connections&connected=ado",
        status_code=status.HTTP_302_FOUND,
    )
