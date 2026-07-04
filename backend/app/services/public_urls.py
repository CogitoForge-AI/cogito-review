from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from app.config import CodeReviewSettings, get_code_review_settings
from app.services.system_settings import OrganizationSettingsRowProxy


def _is_local_only_host(host: str) -> bool:
    return host in {"localhost", "127.0.0.1", "::1"}


def _is_internal_hostname(host: str) -> bool:
    if not host:
        return True
    if _is_local_only_host(host):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return "." not in host
    return False


def _normalize_explicit_base_url(raw: str) -> str:
    trimmed = raw.strip().rstrip("/")
    if not trimmed:
        return ""
    if "://" in trimmed:
        return trimmed
    return f"http://{trimmed}"


def public_api_base_url(
    org_settings: OrganizationSettingsRowProxy | None = None,
    infra: CodeReviewSettings | None = None,
) -> str:
    """Browser-reachable API origin for OAuth/SAML-style callbacks."""
    from app.services.system_settings import get_cached_organization_settings

    org = org_settings or get_cached_organization_settings()
    settings = infra or get_code_review_settings()
    explicit = _normalize_explicit_base_url(org.public_api_url)
    if explicit:
        return explicit

    parsed = urlparse(settings.agent_callback_url.strip())
    if not parsed.scheme or not parsed.netloc:
        msg = "public API URL is not configured"
        raise ValueError(msg)

    host = parsed.hostname or ""
    port = parsed.port
    scheme = parsed.scheme

    if _is_internal_hostname(host):
        host = "localhost"

    if port and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"


def gitlab_webhook_base_url(
    org_settings: OrganizationSettingsRowProxy | None = None,
    infra: CodeReviewSettings | None = None,
) -> str:
    """Origin GitLab uses to POST project webhooks (server-to-server)."""
    from app.services.system_settings import get_cached_organization_settings

    org = org_settings or get_cached_organization_settings()
    settings = infra or get_code_review_settings()
    explicit = _normalize_explicit_base_url(org.public_api_url)
    if explicit:
        return explicit

    parsed = urlparse(settings.agent_callback_url.strip())
    if not parsed.scheme or not parsed.netloc:
        msg = "webhook callback URL is not configured"
        raise ValueError(msg)

    host = parsed.hostname or ""
    port = parsed.port
    scheme = parsed.scheme

    if port and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"


def is_webhook_url_unreachable_from_gitlab_saas(webhook_url: str) -> bool:
    parsed = urlparse(webhook_url)
    host = (parsed.hostname or "").lower()
    if not host:
        return True
    if _is_local_only_host(host) or _is_internal_hostname(host):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local
