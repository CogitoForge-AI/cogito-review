import json
import logging
from uuid import UUID

import asyncpg
from coreview_shared.git.azure_devops import _organization_from_base_url
from coreview_shared.git.comment_events import CommentEventKind
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.api.v1.reviews import _to_review_response
from app.dependencies import get_conn
from app.jobs.review import run_review
from app.observability.metrics import record_webhook_event
from app.providers.factory import build_providers
from app.repositories.git_provider_connections import GitProviderConnectionRepository
from app.repositories.repo_integrations import RepoIntegrationRepository
from app.repositories.reviews import ReviewRepository
from app.schemas.review import ReviewResponse
from app.services.comment_events.coordinator import handle_webhook_comment
from app.services.git_connections import (
    complete_github_app_install_from_webhook,
    revoke_connection_by_installation_id,
)
from app.services.provider_resolution import (
    build_review_runtime_config_for_integration,
    resolve_llm_provider_for_repo,
)
from app.services.review_analytics_events import ingest_provider_analytics_event
from app.services.review_state import is_review_stale
from app.services.system_settings import (
    ensure_organization_settings,
    load_github_app_credentials,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _extract_repo_full_name(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
        repo = payload.get("repository")
        if isinstance(repo, dict):
            full_name = repo.get("full_name")
            if isinstance(full_name, str) and full_name:
                return full_name
    except (json.JSONDecodeError, TypeError):
        return None
    return None


def _extract_ado_repo_full_name(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
        resource = payload.get("resource")
        if not isinstance(resource, dict):
            return None
        repository = resource.get("repository")
        if not isinstance(repository, dict):
            return None
        project = repository.get("project")
        if not isinstance(project, dict):
            return None
        repo_name = repository.get("name", "")
        project_name = project.get("name", "")
        if not repo_name or not project_name:
            return None
        containers = payload.get("resourceContainers", {})
        account = containers.get("account", {})
        base_url = account.get("baseUrl", "") if isinstance(account, dict) else ""
        organization = _organization_from_base_url(base_url)
        if not organization:
            return None
        return f"{organization}/{project_name}/{repo_name}"
    except (json.JSONDecodeError, TypeError):
        return None


def _extract_gitlab_repo_full_name(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
        project = payload.get("project")
        if isinstance(project, dict):
            path_with_namespace = project.get("path_with_namespace")
            if isinstance(path_with_namespace, str) and path_with_namespace:
                return path_with_namespace
    except (json.JSONDecodeError, TypeError):
        return None
    return None


def _assert_repo_matches_integration(
    repo_integration,
    repo_full_name: str,
) -> None:
    if not repo_integration.matches_repo(repo_full_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook repo does not match integration configuration",
        )


async def _enqueue_webhook_review(
    conn: asyncpg.Connection,
    *,
    integration_id: UUID,
    body: bytes,
    repo_full_name: str,
    headers: dict[str, str],
    auth_header: str | None,
    webhook_secret_resolver,
    expected_git_provider: str,
    skip_signature_verification: bool = False,
) -> ReviewResponse | JSONResponse:
    repo_repo = RepoIntegrationRepository(conn)
    resolved = await repo_repo.get_with_team(integration_id)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Integration not found",
        )
    repo_integration, team_id = resolved

    if not repo_integration.enabled:
        record_webhook_event(expected_git_provider, "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "repository not configured for review"},
        )
    if repo_integration.git_provider != expected_git_provider:
        record_webhook_event(expected_git_provider, "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "repository not configured for review"},
        )

    _assert_repo_matches_integration(repo_integration, repo_full_name)

    llm_provider = await resolve_llm_provider_for_repo(conn, repo_integration)
    runtime_config = await build_review_runtime_config_for_integration(
        conn,
        repo_integration,
        llm_provider or _dummy_llm_provider(),
    )

    org_settings = await ensure_organization_settings(conn)
    providers = build_providers(runtime_config, org_settings=org_settings)

    webhook_secret = webhook_secret_resolver(repo_integration)
    if not skip_signature_verification and not providers.git.verify_webhook_signature(
        body,
        auth_header,
        webhook_secret,
        headers=headers,
    ):
        record_webhook_event(expected_git_provider, "auth_failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    analytics_events_ingested = 0
    try:
        analytics_events_ingested = await ingest_provider_analytics_event(
            conn,
            repo_integration=repo_integration,
            body=body,
            headers=headers,
        )
    except NotImplementedError:
        analytics_events_ingested = 0

    coord_result = await handle_webhook_comment(
        conn,
        repo_integration=repo_integration,
        body=body,
        headers=headers,
    )
    if coord_result.kind is CommentEventKind.AGENT_FOLLOWUP:
        record_webhook_event(expected_git_provider, "followup_enqueued")
        if coord_result.followup_review_id is not None:
            followup = await ReviewRepository(conn).get(coord_result.followup_review_id)
            if followup is not None:
                return _to_review_response(followup)
        return JSONResponse(
            status_code=202,
            content={"detail": coord_result.detail or "followup enqueued"},
        )
    if coord_result.kind is CommentEventKind.ANALYTICS_FEEDBACK:
        record_webhook_event(expected_git_provider, "analytics_only")
        return JSONResponse(
            status_code=202,
            content={"detail": coord_result.detail or "analytics event recorded"},
        )
    if coord_result.kind is not CommentEventKind.IGNORED:
        record_webhook_event(expected_git_provider, "comment_handled")
        return JSONResponse(
            status_code=202,
            content={"detail": coord_result.detail},
        )

    if llm_provider is None:
        event = providers.git.parse_webhook(headers, body)
        if event is None:
            outcome = "analytics_only" if analytics_events_ingested else "ignored"
            record_webhook_event(expected_git_provider, outcome)
            detail = (
                "analytics event recorded"
                if analytics_events_ingested
                else "event ignored"
            )
            return JSONResponse(status_code=202, content={"detail": detail})
        record_webhook_event(expected_git_provider, "no_llm")
        return JSONResponse(
            status_code=202,
            content={"detail": "no LLM provider configured"},
        )

    event = providers.git.parse_webhook(headers, body)
    if event is None:
        outcome = "analytics_only" if analytics_events_ingested else "ignored"
        record_webhook_event(expected_git_provider, outcome)
        detail = (
            "analytics event recorded" if analytics_events_ingested else "event ignored"
        )
        return JSONResponse(status_code=202, content={"detail": detail})

    repo_db = ReviewRepository(conn)
    if event.delivery_id:
        existing = await repo_db.get_by_delivery_id(event.delivery_id)
        if existing:
            record_webhook_event(expected_git_provider, "deduped")
            return _to_review_response(existing)

    existing = await repo_db.get_by_repo_pr_sha(
        event.repo_full_name,
        event.pr_number,
        event.head_sha,
    )
    if existing:
        if is_review_stale(
            existing,
            timeout_seconds=org_settings.review_timeout_seconds,
            stale_grace_seconds=org_settings.stale_review_grace_seconds,
        ):
            recovered = await repo_db.reset_for_retry(existing.id)
            if recovered is not None:
                run_review.delay(str(recovered.id))
                logger.warning(
                    "Recovered stale review %s for %s#%s at %s",
                    recovered.id,
                    event.repo_full_name,
                    event.pr_number,
                    event.head_sha,
                )
                return _to_review_response(recovered)
        record_webhook_event(expected_git_provider, "deduped")
        return _to_review_response(existing)

    review = await repo_db.create(
        provider=repo_integration.git_provider,
        repo_full_name=event.repo_full_name,
        pr_number=event.pr_number,
        head_sha=event.head_sha,
        delivery_id=event.delivery_id,
        repo_integration_id=repo_integration.id,
        team_id=team_id,
        pr_title=event.pr_title,
        pr_url=event.pr_url
        or providers.git.build_pr_url(event.repo_full_name, event.pr_number),
    )

    run_review.delay(str(review.id))
    record_webhook_event(expected_git_provider, "enqueued")
    logger.info(
        "Enqueued review %s for %s#%s (integration %s)",
        review.id,
        event.repo_full_name,
        event.pr_number,
        repo_integration.id,
    )
    return _to_review_response(review)


class _DummyLlmProvider:
    provider_id = "analytics"
    base_url = ""
    api_token = ""
    model = ""
    opencode_model = ""


def _extract_installation_id(body: bytes) -> int | None:
    try:
        payload = json.loads(body)
        installation = payload.get("installation")
        if isinstance(installation, dict):
            installation_id = installation.get("id")
            if isinstance(installation_id, int):
                return installation_id
    except (json.JSONDecodeError, TypeError):
        return None
    return None


def _dummy_llm_provider() -> _DummyLlmProvider:
    return _DummyLlmProvider()


@router.post(
    "/github/app",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def github_app_webhook(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()

    credentials = await load_github_app_credentials(conn)
    webhook_secret = credentials.github_app_webhook_secret.strip()
    if not webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App webhook secret is not configured",
        )

    from coreview_shared.git.github import GitHubProvider

    git = GitHubProvider(token="")
    if not git.verify_webhook_signature(body, x_hub_signature_256, webhook_secret):
        record_webhook_event("github", "auth_failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    event_type = (x_github_event or "").strip()
    if event_type == "installation":
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid webhook payload",
            ) from exc
        action = payload.get("action")
        installation_id = _extract_installation_id(body)
        if action == "deleted" and installation_id is not None:
            await revoke_connection_by_installation_id(conn, installation_id)
        elif action in {"created", "added"} and installation_id is not None:
            await complete_github_app_install_from_webhook(
                conn,
                installation_id=installation_id,
            )
        record_webhook_event("github", "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "installation event handled"},
        )

    if event_type == "installation_repositories":
        record_webhook_event("github", "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "installation repository event acknowledged"},
        )

    github_comment_events = {
        "pull_request",
        "pull_request_review_comment",
        "issue_comment",
    }
    if event_type not in github_comment_events:
        record_webhook_event("github", "ignored")
        return JSONResponse(status_code=202, content={"detail": "event ignored"})

    repo_full_name = _extract_repo_full_name(body)
    installation_id = _extract_installation_id(body)
    if not repo_full_name or installation_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    connection = await GitProviderConnectionRepository(
        conn
    ).get_active_by_installation_id(installation_id)
    if connection is None or connection.auth_type != "app":
        record_webhook_event("github", "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "no GitHub App connection for installation"},
        )

    repo_integration = await RepoIntegrationRepository(
        conn
    ).resolve_for_github_app_connection(
        connection_id=connection.id,
        repo_full_name=repo_full_name,
    )
    if repo_integration is None:
        record_webhook_event("github", "ignored")
        return JSONResponse(
            status_code=202,
            content={"detail": "repository not configured for review"},
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=repo_integration.id,
        body=body,
        repo_full_name=repo_full_name,
        headers={
            "X-GitHub-Event": x_github_event or "",
            "X-GitHub-Delivery": x_github_delivery or "",
        },
        auth_header=x_hub_signature_256,
        webhook_secret_resolver=lambda _integration: webhook_secret,
        expected_git_provider="github",
        skip_signature_verification=True,
    )


@router.post(
    "/github/{integration_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def github_webhook_for_integration(
    integration_id: UUID,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()
    repo_full_name = _extract_repo_full_name(body)
    if not repo_full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=integration_id,
        body=body,
        repo_full_name=repo_full_name,
        headers={
            "X-GitHub-Event": x_github_event or "",
            "X-GitHub-Delivery": x_github_delivery or "",
        },
        auth_header=x_hub_signature_256,
        webhook_secret_resolver=lambda integration: integration.github_webhook_secret,
        expected_git_provider="github",
    )


@router.post(
    "/azure-devops/{integration_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def azure_devops_webhook_for_integration(
    integration_id: UUID,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    authorization: str | None = Header(None, alias="Authorization"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()
    repo_full_name = _extract_ado_repo_full_name(body)
    if not repo_full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=integration_id,
        body=body,
        repo_full_name=repo_full_name,
        headers={},
        auth_header=authorization,
        webhook_secret_resolver=lambda integration: (
            f"{integration.ado_webhook_username}:{integration.ado_webhook_password}"
        ),
        expected_git_provider="azure-devops",
    )


@router.post(
    "/gitlab/{integration_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def gitlab_webhook_for_integration(
    integration_id: UUID,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    x_gitlab_event: str | None = Header(None, alias="X-Gitlab-Event"),
    x_gitlab_event_uuid: str | None = Header(None, alias="X-Gitlab-Event-UUID"),
    x_gitlab_token: str | None = Header(None, alias="X-Gitlab-Token"),
    webhook_id: str | None = Header(None, alias="webhook-id"),
    webhook_timestamp: str | None = Header(None, alias="webhook-timestamp"),
    webhook_signature: str | None = Header(None, alias="webhook-signature"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()
    repo_full_name = _extract_gitlab_repo_full_name(body)
    if not repo_full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=integration_id,
        body=body,
        repo_full_name=repo_full_name,
        headers={
            "X-Gitlab-Event": x_gitlab_event or "",
            "X-Gitlab-Event-UUID": x_gitlab_event_uuid or "",
            "webhook-id": webhook_id or "",
            "webhook-timestamp": webhook_timestamp or "",
            "webhook-signature": webhook_signature or "",
            "X-Gitlab-Token": x_gitlab_token or "",
        },
        auth_header=webhook_signature or x_gitlab_token,
        webhook_secret_resolver=lambda integration: integration.gitlab_webhook_secret,
        expected_git_provider="gitlab",
    )


@router.post("/github", status_code=status.HTTP_202_ACCEPTED, response_model=None)
async def github_webhook_legacy(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
) -> JSONResponse:
    logger.warning("Deprecated global GitHub webhook endpoint used")
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "Use per-integration webhook URL: "
                "/api/v1/webhooks/github/{integration_id}"
            )
        },
    )


@router.post("/azure-devops", status_code=status.HTTP_202_ACCEPTED, response_model=None)
async def azure_devops_webhook_legacy(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
) -> JSONResponse:
    logger.warning("Deprecated global Azure DevOps webhook endpoint used")
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "Use per-integration webhook URL: "
                "/api/v1/webhooks/azure-devops/{integration_id}"
            )
        },
    )


@router.post("/gitlab", status_code=status.HTTP_202_ACCEPTED, response_model=None)
async def gitlab_webhook_legacy(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
) -> JSONResponse:
    logger.warning("Deprecated global GitLab webhook endpoint used")
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "Use per-integration webhook URL: "
                "/api/v1/webhooks/gitlab/{integration_id}"
            )
        },
    )


@router.post(
    "/bitbucket/{integration_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def bitbucket_webhook_for_integration(
    integration_id: UUID,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    x_event_key: str | None = Header(None, alias="X-Event-Key"),
    x_hub_signature: str | None = Header(None, alias="X-Hub-Signature"),
    x_hook_uuid: str | None = Header(None, alias="X-Hook-UUID"),
    x_request_uuid: str | None = Header(None, alias="X-Request-UUID"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()
    repo_full_name = _extract_repo_full_name(body)
    if not repo_full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=integration_id,
        body=body,
        repo_full_name=repo_full_name,
        headers={
            "X-Event-Key": x_event_key or "",
            "X-Hook-UUID": x_hook_uuid or "",
            "X-Request-UUID": x_request_uuid or "",
        },
        auth_header=x_hub_signature,
        webhook_secret_resolver=(
            lambda integration: integration.bitbucket_webhook_secret
        ),
        expected_git_provider="bitbucket",
    )


def _extract_bitbucket_dc_repo_full_name(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
        pull_request = payload.get("pullRequest")
        if not isinstance(pull_request, dict):
            return None
        to_ref = pull_request.get("toRef")
        if not isinstance(to_ref, dict):
            return None
        repository = to_ref.get("repository")
        if not isinstance(repository, dict):
            return None
        project = repository.get("project")
        if not isinstance(project, dict):
            return None
        project_key = project.get("key", "")
        repo_slug = repository.get("slug", "")
        if not project_key or not repo_slug:
            return None
        return f"{project_key}/{repo_slug}"
    except (json.JSONDecodeError, TypeError):
        return None


@router.post(
    "/bitbucket-dc/{integration_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=None,
)
async def bitbucket_dc_webhook_for_integration(
    integration_id: UUID,
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
    authorization: str | None = Header(None, alias="Authorization"),
    x_event_key: str | None = Header(None, alias="X-Event-Key"),
    x_request_id: str | None = Header(None, alias="X-Request-Id"),
) -> ReviewResponse | JSONResponse:
    body = await request.body()
    repo_full_name = _extract_bitbucket_dc_repo_full_name(body)
    if not repo_full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid webhook payload",
        )

    return await _enqueue_webhook_review(
        conn,
        integration_id=integration_id,
        body=body,
        repo_full_name=repo_full_name,
        headers={
            "X-Event-Key": x_event_key or "",
            "X-Request-Id": x_request_id or "",
        },
        auth_header=authorization,
        webhook_secret_resolver=lambda integration: (
            f"{integration.bitbucket_dc_webhook_username}:"
            f"{integration.bitbucket_dc_webhook_password}"
        ),
        expected_git_provider="bitbucket-dc",
    )


@router.post("/bitbucket", status_code=status.HTTP_202_ACCEPTED, response_model=None)
async def bitbucket_webhook_legacy(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
) -> JSONResponse:
    logger.warning("Deprecated global Bitbucket webhook endpoint used")
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "Use per-integration webhook URL: "
                "/api/v1/webhooks/bitbucket/{integration_id}"
            )
        },
    )


@router.post("/bitbucket-dc", status_code=status.HTTP_202_ACCEPTED, response_model=None)
async def bitbucket_dc_webhook_legacy(
    request: Request,
    conn: asyncpg.Connection = Depends(get_conn),
) -> JSONResponse:
    logger.warning("Deprecated global Bitbucket DC webhook endpoint used")
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "Use per-integration webhook URL: "
                "/api/v1/webhooks/bitbucket-dc/{integration_id}"
            )
        },
    )
