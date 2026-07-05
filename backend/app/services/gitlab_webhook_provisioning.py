from __future__ import annotations

import base64
import logging
import secrets
from urllib.parse import quote
from uuid import UUID

import httpx
from coreview_shared.git.gitlab import DEFAULT_GITLAB_BASE_URL
from coreview_shared.git.gitlab_oauth import gitlab_api_headers, resolve_gitlab_api_base

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.gitlab_oauth_tokens import get_gitlab_oauth_access_token
from app.services.public_urls import (
    gitlab_webhook_base_url,
    is_webhook_url_unreachable_from_gitlab_saas,
)
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)

COGITO_GITLAB_WEBHOOK_NAME = "Cogito Review"


class GitLabWebhookProvisionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        error_code: str = "gitlab_webhook_provision_failed",
        details: dict[str, str] | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def gitlab_oauth_webhook_auto_provision_enabled(
    connection: GitProviderConnectionRow,
) -> bool:
    return connection.git_provider == "gitlab" and connection.auth_type == "oauth"


def build_gitlab_integration_webhook_url(integration_id: UUID, *, base_url: str) -> str:
    return f"{base_url.rstrip('/')}/api/v1/webhooks/gitlab/{integration_id}"


def _is_gitlab_saas(instance_url: str) -> bool:
    trimmed = instance_url.strip().rstrip("/")
    if not trimmed:
        return True
    return trimmed.rstrip("/") == DEFAULT_GITLAB_BASE_URL.rstrip("/")


def _validate_gitlab_saas_webhook_url(webhook_url: str, *, repo_full_name: str) -> None:
    if not is_webhook_url_unreachable_from_gitlab_saas(webhook_url):
        return
    raise GitLabWebhookProvisionError(
        "GitLab.com cannot register webhooks pointing to localhost, private, or "
        "internal-only URLs. Set COGITO_REVIEW_PUBLIC_API_URL to an HTTPS URL GitLab "
        "can reach (for local development, use a tunnel such as ngrok forwarding "
        "to port 8000).",
        error_code="gitlab_webhook_url_unreachable",
        details={
            "provider": "gitlab",
            "repo_full_name": repo_full_name,
            "webhook_url": webhook_url,
        },
    )


def generate_gitlab_signing_token() -> str:
    key = secrets.token_bytes(32)
    return f"whsec_{base64.b64encode(key).decode('ascii')}"


def generate_gitlab_secret_token() -> str:
    return secrets.token_urlsafe(32)


def _gitlab_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"
    if isinstance(payload, dict):
        message = payload.get("message")
        if isinstance(message, str):
            return message
        if isinstance(message, list):
            return "; ".join(str(item) for item in message)
        error = payload.get("error")
        if isinstance(error, str):
            return error
    return response.text.strip() or f"HTTP {response.status_code}"


def _map_gitlab_hook_error(
    response: httpx.Response,
    *,
    repo_full_name: str,
) -> GitLabWebhookProvisionError:
    status = response.status_code
    gitlab_message = _gitlab_error_message(response)
    details = {
        "provider": "gitlab",
        "repo_full_name": repo_full_name,
        "gitlab_status": str(status),
        "gitlab_message": gitlab_message,
    }

    if status == 401:
        return GitLabWebhookProvisionError(
            "GitLab OAuth token is invalid or expired. "
            "Reconnect GitLab under Team → Git Connections and try again.",
            error_code="gitlab_oauth_unauthorized",
            details=details,
        )
    if status == 403:
        return GitLabWebhookProvisionError(
            f"Insufficient GitLab permissions to create a webhook on project "
            f"'{repo_full_name}'. Maintainer or Owner role is required on the project.",
            error_code="gitlab_insufficient_permissions",
            details=details,
        )
    if status == 404:
        return GitLabWebhookProvisionError(
            f"GitLab project '{repo_full_name}' was not found or is not accessible "
            "with this connection.",
            error_code="gitlab_project_not_found",
            details=details,
        )
    if status == 422:
        if "invalid url" in gitlab_message.lower():
            return GitLabWebhookProvisionError(
                "GitLab.com cannot register webhooks pointing to localhost, "
                "private, or internal-only URLs. Set COGITO_REVIEW_PUBLIC_API_URL "
                "to an HTTPS URL "
                "GitLab can reach (for local development, use a tunnel such as ngrok "
                "forwarding to port 8000).",
                error_code="gitlab_webhook_url_unreachable",
                details=details,
            )
        return GitLabWebhookProvisionError(
            f"GitLab rejected the webhook configuration for '{repo_full_name}': "
            f"{gitlab_message}",
            error_code="gitlab_webhook_invalid",
            details=details,
        )
    if status >= 500:
        return GitLabWebhookProvisionError(
            f"GitLab returned a server error while creating the project webhook: "
            f"{gitlab_message}",
            error_code="gitlab_server_error",
            details=details,
        )
    return GitLabWebhookProvisionError(
        f"Failed to create GitLab project webhook for '{repo_full_name}': "
        f"{gitlab_message}",
        error_code="gitlab_webhook_provision_failed",
        details=details,
    )


async def _create_gitlab_project_hook(
    *,
    api_base: str,
    headers: dict[str, str],
    project_path: str,
    webhook_url: str,
    secret: str,
    use_signing_token: bool,
) -> None:
    payload: dict[str, object] = {
        "url": webhook_url,
        "name": COGITO_GITLAB_WEBHOOK_NAME,
        "description": "Merge request reviews and analytics for Cogito Review",
        "merge_requests_events": True,
        "note_events": True,
        "enable_ssl_verification": webhook_url.startswith("https://"),
    }
    if use_signing_token:
        payload["signing_token"] = secret
    else:
        payload["token"] = secret

    encoded_project = quote(project_path.strip(), safe="")
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{api_base}/projects/{encoded_project}/hooks",
            headers=headers,
            json=payload,
        )
    if response.status_code >= 400:
        raise _map_gitlab_hook_error(
            response,
            repo_full_name=project_path,
        )


async def provision_gitlab_project_webhook(
    conn,
    *,
    connection: GitProviderConnectionRow,
    instance_url: str,
    repo_full_name: str,
    integration_id: UUID,
) -> str:
    project_path = repo_full_name.strip()
    if not project_path:
        raise GitLabWebhookProvisionError(
            "Repository path is required to configure a GitLab project webhook.",
            error_code="gitlab_repo_full_name_required",
        )

    access_token = await get_gitlab_oauth_access_token(conn, connection)
    org = await ensure_organization_settings(conn)
    webhook_url = build_gitlab_integration_webhook_url(
        integration_id,
        base_url=gitlab_webhook_base_url(org),
    )
    if _is_gitlab_saas(instance_url):
        _validate_gitlab_saas_webhook_url(
            webhook_url,
            repo_full_name=project_path,
        )
    signing_token = generate_gitlab_signing_token()
    api_base = resolve_gitlab_api_base(instance_url)
    headers = gitlab_api_headers(access_token)

    try:
        await _create_gitlab_project_hook(
            api_base=api_base,
            headers=headers,
            project_path=project_path,
            webhook_url=webhook_url,
            secret=signing_token,
            use_signing_token=True,
        )
        return signing_token
    except GitLabWebhookProvisionError as exc:
        if exc.error_code != "gitlab_webhook_invalid":
            raise

    logger.info(
        "Retrying GitLab webhook creation for %s with secret token fallback",
        project_path,
    )
    secret_token = generate_gitlab_secret_token()
    await _create_gitlab_project_hook(
        api_base=api_base,
        headers=headers,
        project_path=project_path,
        webhook_url=webhook_url,
        secret=secret_token,
        use_signing_token=False,
    )
    return secret_token
