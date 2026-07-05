from __future__ import annotations

import logging
import secrets
from uuid import UUID

import httpx
from coreview_shared.git.bitbucket_cloud import parse_repo_full_name
from coreview_shared.git.bitbucket_oauth import (
    BITBUCKET_API_BASE,
    bitbucket_api_headers,
)

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.bitbucket_oauth_tokens import get_bitbucket_oauth_access_token
from app.services.public_urls import (
    gitlab_webhook_base_url,
    is_webhook_url_unreachable_from_gitlab_saas,
)
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)

COGITO_BITBUCKET_WEBHOOK_DESCRIPTION = "Cogito Review"
BITBUCKET_WEBHOOK_EVENTS = (
    "pullrequest:created",
    "pullrequest:updated",
    "pullrequest:comment_created",
)


class BitbucketWebhookProvisionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        error_code: str = "bitbucket_webhook_provision_failed",
        details: dict[str, str] | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def bitbucket_oauth_webhook_auto_provision_enabled(
    connection: GitProviderConnectionRow,
) -> bool:
    return connection.git_provider == "bitbucket" and connection.auth_type == "oauth"


def build_bitbucket_integration_webhook_url(
    integration_id: UUID,
    *,
    base_url: str,
) -> str:
    return f"{base_url.rstrip('/')}/api/v1/webhooks/bitbucket/{integration_id}"


def generate_bitbucket_webhook_secret() -> str:
    return secrets.token_urlsafe(32)


def _bitbucket_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str):
                return message
        message = payload.get("message")
        if isinstance(message, str):
            return message
    return response.text.strip() or f"HTTP {response.status_code}"


def _map_bitbucket_hook_error(
    response: httpx.Response,
    *,
    repo_full_name: str,
) -> BitbucketWebhookProvisionError:
    status = response.status_code
    bitbucket_message = _bitbucket_error_message(response)
    details = {
        "provider": "bitbucket",
        "repo_full_name": repo_full_name,
        "bitbucket_status": str(status),
        "bitbucket_message": bitbucket_message,
    }
    if status == 401:
        return BitbucketWebhookProvisionError(
            "Bitbucket OAuth token is invalid or expired. "
            "Reconnect Bitbucket under Team → Git Connections and try again.",
            error_code="bitbucket_oauth_unauthorized",
            details=details,
        )
    if status == 403:
        return BitbucketWebhookProvisionError(
            f"Insufficient Bitbucket permissions to create a webhook on "
            f"'{repo_full_name}'. Ensure the OAuth consumer has webhook and "
            "repository permissions.",
            error_code="bitbucket_insufficient_permissions",
            details=details,
        )
    if status == 404:
        return BitbucketWebhookProvisionError(
            f"Bitbucket repository '{repo_full_name}' was not found or is not "
            "accessible with this connection.",
            error_code="bitbucket_repo_not_found",
            details=details,
        )
    if status == 400 and "url" in bitbucket_message.lower():
        return BitbucketWebhookProvisionError(
            "Bitbucket cannot register webhooks pointing to localhost, private, "
            "or internal-only URLs. Set COGITO_REVIEW_PUBLIC_API_URL to an HTTPS "
            "URL Bitbucket can reach (for local development, use a tunnel such as "
            "ngrok forwarding to port 8000).",
            error_code="bitbucket_webhook_url_unreachable",
            details=details,
        )
    if status >= 500:
        return BitbucketWebhookProvisionError(
            f"Bitbucket returned a server error while creating the repository "
            f"webhook: {bitbucket_message}",
            error_code="bitbucket_server_error",
            details=details,
        )
    return BitbucketWebhookProvisionError(
        f"Failed to create Bitbucket repository webhook for '{repo_full_name}': "
        f"{bitbucket_message}",
        error_code="bitbucket_webhook_provision_failed",
        details=details,
    )


def _validate_bitbucket_webhook_url(webhook_url: str, *, repo_full_name: str) -> None:
    if not is_webhook_url_unreachable_from_gitlab_saas(webhook_url):
        return
    raise BitbucketWebhookProvisionError(
        "Bitbucket cannot register webhooks pointing to localhost, private, or "
        "internal-only URLs. Set COGITO_REVIEW_PUBLIC_API_URL to an HTTPS URL "
        "Bitbucket can reach (for local development, use a tunnel such as ngrok "
        "forwarding to port 8000).",
        error_code="bitbucket_webhook_url_unreachable",
        details={
            "provider": "bitbucket",
            "repo_full_name": repo_full_name,
            "webhook_url": webhook_url,
        },
    )


async def _create_bitbucket_repo_hook(
    *,
    headers: dict[str, str],
    workspace: str,
    repo_slug: str,
    webhook_url: str,
    secret: str,
) -> None:
    payload = {
        "description": COGITO_BITBUCKET_WEBHOOK_DESCRIPTION,
        "url": webhook_url,
        "active": True,
        "secret": secret,
        "events": list(BITBUCKET_WEBHOOK_EVENTS),
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{BITBUCKET_API_BASE}/repositories/{workspace}/{repo_slug}/hooks",
            headers=headers,
            json=payload,
        )
    if response.status_code >= 400:
        raise _map_bitbucket_hook_error(
            response,
            repo_full_name=f"{workspace}/{repo_slug}",
        )


async def provision_bitbucket_repo_webhook(
    conn,
    *,
    connection: GitProviderConnectionRow,
    repo_full_name: str,
    integration_id: UUID,
) -> str:
    repo = repo_full_name.strip()
    if not repo:
        raise BitbucketWebhookProvisionError(
            "Repository path is required to configure a Bitbucket repository webhook.",
            error_code="bitbucket_repo_full_name_required",
        )

    try:
        workspace, repo_slug = parse_repo_full_name(repo)
    except ValueError as exc:
        raise BitbucketWebhookProvisionError(
            str(exc),
            error_code="bitbucket_invalid_repo_full_name",
        ) from exc

    connection_workspace = connection.instance_url.strip().lower()
    if connection_workspace and workspace.lower() != connection_workspace:
        raise BitbucketWebhookProvisionError(
            f"Repository workspace '{workspace}' does not match connection workspace "
            f"'{connection_workspace}'.",
            error_code="bitbucket_workspace_mismatch",
        )

    access_token = await get_bitbucket_oauth_access_token(conn, connection)
    org = await ensure_organization_settings(conn)
    webhook_url = build_bitbucket_integration_webhook_url(
        integration_id,
        base_url=gitlab_webhook_base_url(org),
    )
    _validate_bitbucket_webhook_url(webhook_url, repo_full_name=repo)
    secret = generate_bitbucket_webhook_secret()
    headers = bitbucket_api_headers(access_token)

    await _create_bitbucket_repo_hook(
        headers=headers,
        workspace=workspace,
        repo_slug=repo_slug,
        webhook_url=webhook_url,
        secret=secret,
    )
    logger.info(
        "Provisioned Bitbucket repository webhook for %s integration %s",
        repo,
        integration_id,
    )
    return secret
