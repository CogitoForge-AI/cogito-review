from __future__ import annotations

import logging
from uuid import UUID

import httpx
from coreview_shared.git.ado_oauth import (
    ADO_API_VERSION,
    ado_api_headers,
    normalize_ado_organization,
)
from coreview_shared.git.ado_service_hooks import (
    build_integration_webhook_url,
    create_pull_request_subscriptions,
    delete_subscriptions,
    generate_webhook_basic_credentials,
)
from coreview_shared.git.azure_devops import parse_repo_full_name

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.services.ado_oauth_tokens import get_ado_oauth_access_token
from app.services.public_urls import gitlab_webhook_base_url
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)


class AdoWebhookProvisionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        error_code: str = "ado_webhook_provision_failed",
        details: dict[str, str] | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def ado_oauth_webhook_auto_provision_enabled(
    connection: GitProviderConnectionRow,
) -> bool:
    return connection.git_provider == "azure-devops" and connection.auth_type == "oauth"


def _ado_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"
    if isinstance(payload, dict):
        message = payload.get("message")
        if isinstance(message, str):
            return message
    return response.text.strip() or f"HTTP {response.status_code}"


def _map_ado_hook_error(
    response: httpx.Response,
    *,
    repo_full_name: str,
) -> AdoWebhookProvisionError:
    status = response.status_code
    ado_message = _ado_error_message(response)
    details = {
        "provider": "azure-devops",
        "repo_full_name": repo_full_name,
        "ado_status": str(status),
        "ado_message": ado_message,
    }
    if status == 401:
        return AdoWebhookProvisionError(
            "Azure DevOps OAuth token is invalid or expired. "
            "Reconnect Azure DevOps under Team → Git Connections and try again.",
            error_code="ado_oauth_unauthorized",
            details=details,
        )
    if status == 403:
        return AdoWebhookProvisionError(
            f"Insufficient Azure DevOps permissions to create service hooks for "
            f"'{repo_full_name}'. Project Collection Administrator or equivalent "
            "permissions may be required.",
            error_code="ado_insufficient_permissions",
            details=details,
        )
    if status == 404:
        return AdoWebhookProvisionError(
            f"Azure DevOps project or repository '{repo_full_name}' was not found "
            "or is not accessible with this connection.",
            error_code="ado_project_not_found",
            details=details,
        )
    if status >= 500:
        return AdoWebhookProvisionError(
            f"Azure DevOps returned a server error while creating service hooks: "
            f"{ado_message}",
            error_code="ado_server_error",
            details=details,
        )
    return AdoWebhookProvisionError(
        f"Failed to create Azure DevOps service hooks for '{repo_full_name}': "
        f"{ado_message}",
        error_code="ado_webhook_provision_failed",
        details=details,
    )


async def _resolve_project_id(
    *,
    token: str,
    organization: str,
    project_name: str,
) -> str:
    headers = ado_api_headers(token)
    url = (
        f"https://dev.azure.com/{organization}/_apis/projects/{project_name}"
        f"?api-version={ADO_API_VERSION}"
    )
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, headers=headers)
        if response.status_code >= 400:
            raise _map_ado_hook_error(
                response,
                repo_full_name=f"{organization}/{project_name}",
            )
        data = response.json()
    project_id = data.get("id") if isinstance(data, dict) else None
    if not isinstance(project_id, str) or not project_id:
        msg = f"Azure DevOps project id missing for {project_name}"
        raise AdoWebhookProvisionError(msg)
    return project_id


async def provision_ado_service_hooks(
    conn,
    *,
    connection: GitProviderConnectionRow,
    repo_full_name: str,
    integration_id: UUID,
) -> tuple[str, str, list[str]]:
    trimmed = repo_full_name.strip()
    if not trimmed:
        raise AdoWebhookProvisionError(
            "Repository path is required to configure Azure DevOps service hooks.",
            error_code="ado_repo_full_name_required",
        )

    organization = normalize_ado_organization(connection.instance_url)
    org, project, repo = parse_repo_full_name(trimmed, organization=organization)
    if org.lower() != organization:
        raise AdoWebhookProvisionError(
            f"Repository organization '{org}' does not match connection organization "
            f"'{organization}'.",
            error_code="ado_organization_mismatch",
            details={"repo_full_name": trimmed},
        )

    access_token = await get_ado_oauth_access_token(conn, connection)
    project_id = await _resolve_project_id(
        token=access_token,
        organization=organization,
        project_name=project,
    )
    org = await ensure_organization_settings(conn)
    webhook_url = build_integration_webhook_url(
        integration_id,
        gitlab_webhook_base_url(org),
    )
    credentials = generate_webhook_basic_credentials()
    try:
        subscriptions = await create_pull_request_subscriptions(
            token=access_token,
            organization=organization,
            project_id=project_id,
            repository=repo,
            webhook_url=webhook_url,
            basic_auth=credentials,
        )
    except httpx.HTTPStatusError as exc:
        raise _map_ado_hook_error(
            exc.response,
            repo_full_name=trimmed,
        ) from exc
    except httpx.HTTPError as exc:
        msg = "Unexpected error while creating Azure DevOps service hooks."
        raise AdoWebhookProvisionError(
            msg,
            error_code="ado_webhook_provision_failed",
            details={"provider": "azure-devops", "reason": str(exc)},
        ) from exc

    subscription_ids = [item.id for item in subscriptions]
    logger.info(
        "Provisioned %d Azure DevOps service hooks for %s",
        len(subscription_ids),
        trimmed,
    )
    return credentials.username, credentials.password, subscription_ids


async def cleanup_ado_service_hooks(
    conn,
    *,
    connection: GitProviderConnectionRow,
    subscription_ids: list[str],
) -> None:
    if not subscription_ids:
        return
    organization = normalize_ado_organization(connection.instance_url)
    if not organization:
        return
    try:
        token = await get_ado_oauth_access_token(conn, connection)
    except ValueError:
        logger.warning(
            "Skipping Azure DevOps service hook cleanup; OAuth token unavailable."
        )
        return
    try:
        await delete_subscriptions(
            token=token,
            organization=organization,
            subscription_ids=subscription_ids,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Failed to delete Azure DevOps service hooks for connection %s: %s",
            connection.id,
            exc,
        )
