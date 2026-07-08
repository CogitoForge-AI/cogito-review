from __future__ import annotations

import logging
import secrets
from uuid import UUID

import httpx
from coreview_shared.git.github_oauth import GITHUB_API_BASE, github_api_headers

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.github_oauth_tokens import get_github_oauth_access_token
from app.services.public_urls import (
    gitlab_webhook_base_url,
    is_webhook_url_unreachable_from_gitlab_saas,
)
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)

COGITO_GITHUB_WEBHOOK_NAME = "Cogito Review"
GITHUB_WEBHOOK_EVENTS = (
    "pull_request",
    "pull_request_review_comment",
)


class GitHubWebhookProvisionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        error_code: str = "github_webhook_provision_failed",
        details: dict[str, str] | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def github_oauth_webhook_auto_provision_enabled(
    connection: GitProviderConnectionRow,
) -> bool:
    return connection.git_provider == "github" and connection.auth_type == "oauth"


def build_github_integration_webhook_url(
    integration_id: UUID,
    *,
    base_url: str,
) -> str:
    return f"{base_url.rstrip('/')}/api/v1/webhooks/github/{integration_id}"


def generate_github_webhook_secret() -> str:
    return secrets.token_urlsafe(32)


def _github_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"
    if isinstance(payload, dict):
        message = payload.get("message")
        if isinstance(message, str):
            return message
    return response.text.strip() or f"HTTP {response.status_code}"


def _map_github_hook_error(
    response: httpx.Response,
    *,
    repo_full_name: str,
) -> GitHubWebhookProvisionError:
    status = response.status_code
    github_message = _github_error_message(response)
    details = {
        "provider": "github",
        "repo_full_name": repo_full_name,
        "github_status": str(status),
        "github_message": github_message,
    }
    if status == 401:
        return GitHubWebhookProvisionError(
            "GitHub OAuth token is invalid or expired. "
            "Reconnect GitHub under Team → Git Connections and try again.",
            error_code="github_oauth_unauthorized",
            details=details,
        )
    if status == 403:
        return GitHubWebhookProvisionError(
            f"Insufficient GitHub permissions to create a webhook on "
            f"'{repo_full_name}'. Ensure the OAuth App has admin:repo_hook scope "
            "and you have Admin access to the repository.",
            error_code="github_insufficient_permissions",
            details=details,
        )
    if status == 404:
        return GitHubWebhookProvisionError(
            f"GitHub repository '{repo_full_name}' was not found or is not "
            "accessible with this connection.",
            error_code="github_repo_not_found",
            details=details,
        )
    if status >= 500:
        return GitHubWebhookProvisionError(
            f"GitHub returned a server error while creating the repository "
            f"webhook: {github_message}",
            error_code="github_server_error",
            details=details,
        )
    return GitHubWebhookProvisionError(
        f"Failed to create GitHub repository webhook for '{repo_full_name}': "
        f"{github_message}",
        error_code="github_webhook_provision_failed",
        details=details,
    )


def _validate_github_webhook_url(webhook_url: str, *, repo_full_name: str) -> None:
    if not is_webhook_url_unreachable_from_gitlab_saas(webhook_url):
        return
    raise GitHubWebhookProvisionError(
        "GitHub cannot register webhooks pointing to localhost, private, or "
        "internal-only URLs. Set COGITO_REVIEW_PUBLIC_API_URL to an HTTPS URL "
        "GitHub can reach (for local development, use a tunnel such as ngrok "
        "forwarding to port 8000).",
        error_code="github_webhook_url_unreachable",
        details={
            "provider": "github",
            "repo_full_name": repo_full_name,
            "webhook_url": webhook_url,
        },
    )


async def _find_existing_hook_secret(
    *,
    headers: dict[str, str],
    repo_full_name: str,
    webhook_url: str,
) -> str | None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/repos/{repo_full_name}/hooks",
            headers=headers,
        )
    if response.status_code >= 400:
        return None
    data = response.json()
    if not isinstance(data, list):
        return None
    for hook in data:
        if not isinstance(hook, dict):
            continue
        config = hook.get("config")
        if not isinstance(config, dict):
            continue
        url = config.get("url")
        if url == webhook_url:
            secret = config.get("secret")
            if isinstance(secret, str) and secret:
                return secret
            return generate_github_webhook_secret()
    return None


async def _create_github_repo_hook(
    *,
    headers: dict[str, str],
    repo_full_name: str,
    webhook_url: str,
    secret: str,
) -> None:
    payload = {
        "name": "web",
        "active": True,
        "events": list(GITHUB_WEBHOOK_EVENTS),
        "config": {
            "url": webhook_url,
            "content_type": "json",
            "secret": secret,
            "insecure_ssl": "0",
        },
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{GITHUB_API_BASE}/repos/{repo_full_name}/hooks",
            headers=headers,
            json=payload,
        )
    if response.status_code >= 400:
        raise _map_github_hook_error(response, repo_full_name=repo_full_name)


async def provision_github_repo_webhook(
    conn,
    *,
    connection: GitProviderConnectionRow,
    repo_full_name: str,
    integration_id: UUID,
) -> str:
    repo = repo_full_name.strip()
    if not repo:
        raise GitHubWebhookProvisionError(
            "Repository path is required to configure a GitHub repository webhook.",
            error_code="github_repo_full_name_required",
        )

    access_token = await get_github_oauth_access_token(conn, connection)
    org = await ensure_organization_settings(conn)
    webhook_url = build_github_integration_webhook_url(
        integration_id,
        base_url=gitlab_webhook_base_url(org),
    )
    _validate_github_webhook_url(webhook_url, repo_full_name=repo)
    headers = github_api_headers(access_token)

    existing_secret = await _find_existing_hook_secret(
        headers=headers,
        repo_full_name=repo,
        webhook_url=webhook_url,
    )
    if existing_secret is not None:
        logger.info(
            "Reusing existing GitHub repository webhook for %s integration %s",
            repo,
            integration_id,
        )
        return existing_secret

    secret = generate_github_webhook_secret()
    await _create_github_repo_hook(
        headers=headers,
        repo_full_name=repo,
        webhook_url=webhook_url,
        secret=secret,
    )
    logger.info(
        "Provisioned GitHub repository webhook for %s integration %s",
        repo,
        integration_id,
    )
    return secret
