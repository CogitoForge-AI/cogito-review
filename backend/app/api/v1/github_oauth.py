from urllib.parse import quote
from uuid import UUID

import asyncpg
from coreview_shared.git.github_oauth import GitHubOAuthError
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import RedirectResponse

from app.dependencies import get_conn
from app.schemas.git_connection import GitHubOAuthRedirectUriResponse
from app.services.git_connection_flows.oauth_state import verify_oauth_state
from app.services.git_connections import complete_github_oauth_connection
from app.services.git_credential_validation import GitCredentialValidationError
from app.services.public_urls import public_api_base_url
from app.services.system_settings import ensure_organization_settings

router = APIRouter()


@router.get("/redirect-uri", response_model=GitHubOAuthRedirectUriResponse)
async def get_github_oauth_redirect_uri(
    conn: asyncpg.Connection = Depends(get_conn),
) -> GitHubOAuthRedirectUriResponse:
    org = await ensure_organization_settings(conn)
    redirect_uri = f"{public_api_base_url(org)}/api/v1/github/oauth/callback"
    return GitHubOAuthRedirectUriResponse(redirect_uri=redirect_uri)


@router.get("/callback")
async def github_oauth_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    conn: asyncpg.Connection = Depends(get_conn),
) -> RedirectResponse:
    org = await ensure_organization_settings(conn)
    frontend = org.frontend_url.rstrip("/")
    team_id: UUID | None = None
    if not code or not state:
        return RedirectResponse(
            url=(
                f"{frontend}?tab=git-connections"
                "&github_oauth_error=Missing+OAuth+code+or+state"
            ),
            status_code=status.HTTP_302_FOUND,
        )
    try:
        team_id, _, _ = verify_oauth_state(state, provider_label="GitHub")
        await complete_github_oauth_connection(conn, code=code, state=state)
    except GitHubOAuthError as exc:
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=(
                f"{frontend}{team_path}?tab=git-connections"
                f"&github_oauth_error={quote(str(exc))}"
            ),
            status_code=status.HTTP_302_FOUND,
        )
    except GitCredentialValidationError as exc:
        message = quote(
            exc.result.message or "GitHub OAuth connection validation failed"
        )
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=(
                f"{frontend}{team_path}?tab=git-connections"
                f"&github_oauth_error={message}"
            ),
            status_code=status.HTTP_302_FOUND,
        )
    except ValueError as exc:
        team_path = f"/teams/{team_id}" if team_id is not None else ""
        return RedirectResponse(
            url=(
                f"{frontend}{team_path}?tab=git-connections"
                f"&github_oauth_error={quote(str(exc))}"
            ),
            status_code=status.HTTP_302_FOUND,
        )

    return RedirectResponse(
        url=(f"{frontend}/teams/{team_id}?tab=git-connections&connected=github-oauth"),
        status_code=status.HTTP_302_FOUND,
    )
