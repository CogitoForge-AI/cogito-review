from __future__ import annotations

import secrets
from dataclasses import dataclass
from uuid import UUID

import httpx

from coreview_shared.git.ado_oauth import ADO_API_VERSION, ado_api_headers

COGITO_ADO_WEBHOOK_DESCRIPTION = "Pull request reviews and analytics for Cogito Review"

PULL_REQUEST_HOOK_EVENTS = (
    "git.pullrequest.created",
    "git.pullrequest.updated",
    "git.pullrequest.commented.on",
)


@dataclass(frozen=True, slots=True)
class AdoWebhookBasicCredentials:
    username: str
    password: str


@dataclass(frozen=True, slots=True)
class AdoServiceHookSubscription:
    id: str
    event_type: str


def build_integration_webhook_url(integration_id: UUID, public_base: str) -> str:
    base = public_base.rstrip("/")
    return f"{base}/api/v1/webhooks/azure-devops/{integration_id}"


def generate_webhook_basic_credentials() -> AdoWebhookBasicCredentials:
    return AdoWebhookBasicCredentials(
        username=f"cogito-{secrets.token_hex(8)}",
        password=secrets.token_urlsafe(32),
    )


def _subscription_payload(
    *,
    event_type: str,
    project_id: str,
    repository: str,
    webhook_url: str,
    username: str,
    password: str,
) -> dict[str, object]:
    return {
        "publisherId": "tfs",
        "eventType": event_type,
        "resourceVersion": "1.0",
        "consumerId": "webHooks",
        "consumerActionId": "httpRequest",
        "publisherInputs": {
            "projectId": project_id,
            "repository": repository,
        },
        "consumerInputs": {
            "url": webhook_url,
            "basicAuthUsername": username,
            "basicAuthPassword": password,
        },
    }


async def create_pull_request_subscriptions(
    *,
    token: str,
    organization: str,
    project_id: str,
    repository: str,
    webhook_url: str,
    basic_auth: AdoWebhookBasicCredentials,
    client: httpx.AsyncClient | None = None,
) -> list[AdoServiceHookSubscription]:
    org = organization.strip()
    headers = ado_api_headers(token)
    url = (
        f"https://dev.azure.com/{org}/_apis/hook/subscriptions"
        f"?api-version={ADO_API_VERSION}"
    )
    created: list[AdoServiceHookSubscription] = []

    async def _post(payload: dict[str, object]) -> httpx.Response:
        if client is not None:
            return await client.post(url, headers=headers, json=payload)
        async with httpx.AsyncClient(timeout=30.0) as owned:
            return await owned.post(url, headers=headers, json=payload)

    for event_type in PULL_REQUEST_HOOK_EVENTS:
        payload = _subscription_payload(
            event_type=event_type,
            project_id=project_id,
            repository=repository,
            webhook_url=webhook_url,
            username=basic_auth.username,
            password=basic_auth.password,
        )
        response = await _post(payload)
        response.raise_for_status()
        data = response.json()
        subscription_id = data.get("id") if isinstance(data, dict) else None
        if not isinstance(subscription_id, str) or not subscription_id:
            msg = f"Azure DevOps service hook response missing id for {event_type}"
            raise ValueError(msg)
        created.append(
            AdoServiceHookSubscription(id=subscription_id, event_type=event_type)
        )
    return created


async def delete_subscription(
    *,
    token: str,
    organization: str,
    subscription_id: str,
    client: httpx.AsyncClient | None = None,
) -> None:
    org = organization.strip()
    headers = ado_api_headers(token)
    url = (
        f"https://dev.azure.com/{org}/_apis/hook/subscriptions/{subscription_id}"
        f"?api-version={ADO_API_VERSION}"
    )

    async def _delete() -> httpx.Response:
        if client is not None:
            return await client.delete(url, headers=headers)
        async with httpx.AsyncClient(timeout=30.0) as owned:
            return await owned.delete(url, headers=headers)

    response = await _delete()
    if response.status_code == 404:
        return
    response.raise_for_status()


async def delete_subscriptions(
    *,
    token: str,
    organization: str,
    subscription_ids: list[str],
) -> None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        for subscription_id in subscription_ids:
            if not subscription_id.strip():
                continue
            await delete_subscription(
                token=token,
                organization=organization,
                subscription_id=subscription_id,
                client=client,
            )
