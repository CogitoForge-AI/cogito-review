"""Organization system settings resolver (DB-only for editable fields)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.config import (
    CodeReviewSettings,
    Settings,
    get_code_review_settings,
    get_settings,
)
from app.repositories.organization_settings import (
    OrganizationGithubAppRepository,
    OrganizationSettingsRepository,
)
from app.repositories.organizations import DEFAULT_ORG_ID, OrganizationRepository
from app.schemas.system_settings import (
    SystemGithubAppUpdate,
    SystemSettingsAnalytics,
    SystemSettingsApplication,
    SystemSettingsGeneral,
    SystemSettingsGithubApp,
    SystemSettingsInfrastructure,
    SystemSettingsResponse,
    SystemSettingsReview,
    SystemSettingsRuntimeLimits,
    SystemSettingsUpdate,
)
from app.services.secrets import decrypt_secret, encrypt_secret

_CACHE_TTL_SECONDS = 30.0
_settings_cache: tuple[float, OrganizationSettingsRowProxy | None] = (0.0, None)


@dataclass(frozen=True, slots=True)
class OrganizationSettingsRowProxy:
    """Runtime view of DB organization_settings used by consumers."""

    organization_id: UUID
    organization_name: str
    review_timeout_seconds: int
    opencode_agent: str
    opencode_log_level: str
    default_system_prompt: str
    stale_review_grace_seconds: int
    analytics_rolling_days: int
    analytics_low_sample_threshold: int
    analytics_backfill_days: int
    analytics_rollup_interval_seconds: int
    usage_rollup_window_days: int
    usage_rollup_interval_seconds: int
    session_ttl_seconds: int
    frontend_url: str
    public_api_url: str
    agent_mem_limit: str
    agent_cpus: float
    worker_concurrency: int
    agent_image: str
    cors_origins: list[str]
    recent_review_limit: int


@dataclass(frozen=True, slots=True)
class GithubAppCredentials:
    github_app_id: str
    github_app_slug: str
    github_app_private_key: str
    github_app_webhook_secret: str

    @property
    def configured(self) -> bool:
        return bool(
            self.github_app_id.strip()
            and self.github_app_private_key.strip()
            and self.github_app_slug.strip()
        )


def invalidate_system_settings_cache() -> None:
    global _settings_cache
    _settings_cache = (0.0, None)


async def ensure_organization_settings(
    conn: asyncpg.Connection | None = None,
) -> OrganizationSettingsRowProxy:
    now = time.monotonic()
    cached_at, cached = _settings_cache
    if cached is not None and now - cached_at < _CACHE_TTL_SECONDS:
        return cached
    if conn is not None:
        return await load_organization_settings(conn, use_cache=True)
    from app.database import run_with_connection

    return await run_with_connection(load_organization_settings)


def get_cached_organization_settings() -> OrganizationSettingsRowProxy:
    """Return cached org settings or load synchronously (for sync call sites)."""
    cached_at, cached = _settings_cache
    if cached is not None and time.monotonic() - cached_at < _CACHE_TTL_SECONDS:
        return cached

    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(ensure_organization_settings())

    msg = (
        "organization settings cache is empty; call ensure_organization_settings "
        "from async code before using get_cached_organization_settings"
    )
    raise RuntimeError(msg)


def bootstrap_cors_origins_sync() -> list[str]:
    """Read CORS origins from DB once at API process startup."""
    import asyncio

    import asyncpg

    app_settings = get_settings()

    async def _read() -> list[str]:
        conn = await asyncpg.connect(app_settings.database_url)
        try:
            row = await conn.fetchrow(
                "SELECT cors_origins FROM organization_settings LIMIT 1"
            )
            if row and row["cors_origins"]:
                return list(row["cors_origins"])
        finally:
            await conn.close()
        return ["http://localhost:5173"]

    try:
        return asyncio.run(_read())
    except Exception:
        return ["http://localhost:5173"]


def resolve_combined_system_prompt(
    org_prompt: str,
    repo_prompt: str,
) -> str:
    parts = [part.strip() for part in (org_prompt, repo_prompt) if part.strip()]
    return "\n\n".join(parts)


async def load_organization_settings(
    conn: asyncpg.Connection,
    *,
    organization_id: UUID = DEFAULT_ORG_ID,
    use_cache: bool = True,
) -> OrganizationSettingsRowProxy:
    global _settings_cache
    now = time.monotonic()
    if use_cache:
        cached_at, cached = _settings_cache
        if cached is not None and now - cached_at < _CACHE_TTL_SECONDS:
            return cached

    settings_repo = OrganizationSettingsRepository(conn)
    org_repo = OrganizationRepository(conn)
    row = await settings_repo.get(organization_id)
    org = await org_repo.get(organization_id)
    org_name = org.name if org else "Default Organization"

    proxy = OrganizationSettingsRowProxy(
        organization_id=row.organization_id,
        organization_name=org_name,
        review_timeout_seconds=row.review_timeout_seconds,
        opencode_agent=row.opencode_agent,
        opencode_log_level=row.opencode_log_level,
        default_system_prompt=row.default_system_prompt,
        stale_review_grace_seconds=row.stale_review_grace_seconds,
        analytics_rolling_days=row.analytics_rolling_days,
        analytics_low_sample_threshold=row.analytics_low_sample_threshold,
        analytics_backfill_days=row.analytics_backfill_days,
        analytics_rollup_interval_seconds=row.analytics_rollup_interval_seconds,
        usage_rollup_window_days=row.usage_rollup_window_days,
        usage_rollup_interval_seconds=row.usage_rollup_interval_seconds,
        session_ttl_seconds=row.session_ttl_seconds,
        frontend_url=row.frontend_url,
        public_api_url=row.public_api_url,
        agent_mem_limit=row.agent_mem_limit,
        agent_cpus=row.agent_cpus,
        worker_concurrency=row.worker_concurrency,
        agent_image=row.agent_image,
        cors_origins=list(row.cors_origins),
        recent_review_limit=row.recent_review_limit,
    )
    _settings_cache = (now, proxy)
    return proxy


async def load_github_app_credentials(
    conn: asyncpg.Connection,
    *,
    organization_id: UUID = DEFAULT_ORG_ID,
) -> GithubAppCredentials:
    row = await OrganizationGithubAppRepository(conn).get(organization_id)
    if row is None:
        return GithubAppCredentials("", "", "", "")
    return GithubAppCredentials(
        github_app_id=row.github_app_id,
        github_app_slug=row.github_app_slug,
        github_app_private_key=decrypt_secret(row.github_app_private_key_encrypted),
        github_app_webhook_secret=decrypt_secret(
            row.github_app_webhook_secret_encrypted
        ),
    )


def github_app_configured_from_credentials(credentials: GithubAppCredentials) -> bool:
    return credentials.configured


async def github_app_configured(conn: asyncpg.Connection) -> bool:
    credentials = await load_github_app_credentials(conn)
    return credentials.configured


def _infrastructure_section(
    infra: CodeReviewSettings,
    app_settings: Settings,
) -> SystemSettingsInfrastructure:
    return SystemSettingsInfrastructure(
        runtime_provider=infra.runtime_provider,
        workspace_root=infra.workspace_root,
        docker_host=infra.docker_host,
        agent_network=infra.agent_network,
        k8s_namespace=infra.k8s_namespace,
        k8s_run_namespace=infra.k8s_run_namespace,
        k8s_installation_ref=infra.k8s_installation_ref,
        k8s_runtime_policy_ref=infra.k8s_runtime_policy_ref,
        k8s_scaling_policy_ref=infra.k8s_scaling_policy_ref,
        auth_enabled=infra.auth_enabled,
        bootstrap_org_admin_email=infra.bootstrap_org_admin_email,
        metrics_enabled=infra.metrics_enabled,
        metrics_bind_host=infra.metrics_bind_host,
        metrics_bind_port=infra.metrics_bind_port,
        static_dir=app_settings.static_dir,
        app_version=app_settings.app_version,
    )


async def get_system_settings_response(
    conn: asyncpg.Connection,
) -> SystemSettingsResponse:
    settings = await load_organization_settings(conn, use_cache=False)
    github_row = await OrganizationGithubAppRepository(conn).get()
    infra = get_code_review_settings()
    app_settings = get_settings()

    github_app = SystemSettingsGithubApp(
        configured=bool(
            github_row
            and github_row.github_app_id.strip()
            and github_row.github_app_slug.strip()
            and github_row.github_app_private_key_encrypted.strip()
        ),
        github_app_id=github_row.github_app_id if github_row else "",
        github_app_slug=github_row.github_app_slug if github_row else "",
        private_key_configured=bool(
            github_row and github_row.github_app_private_key_encrypted.strip()
        ),
        webhook_secret_configured=bool(
            github_row and github_row.github_app_webhook_secret_encrypted.strip()
        ),
    )

    settings_row = await OrganizationSettingsRepository(conn).get()
    return SystemSettingsResponse(
        general=SystemSettingsGeneral(
            organization_name=settings.organization_name,
            frontend_url=settings.frontend_url,
            public_api_url=settings.public_api_url,
            session_ttl_seconds=settings.session_ttl_seconds,
        ),
        review=SystemSettingsReview(
            review_timeout_seconds=settings.review_timeout_seconds,
            opencode_agent=settings.opencode_agent,
            opencode_log_level=settings.opencode_log_level,
            default_system_prompt=settings.default_system_prompt,
            stale_review_grace_seconds=settings.stale_review_grace_seconds,
        ),
        analytics=SystemSettingsAnalytics(
            analytics_rolling_days=settings.analytics_rolling_days,
            analytics_low_sample_threshold=settings.analytics_low_sample_threshold,
            analytics_backfill_days=settings.analytics_backfill_days,
            analytics_rollup_interval_seconds=settings.analytics_rollup_interval_seconds,
            usage_rollup_window_days=settings.usage_rollup_window_days,
            usage_rollup_interval_seconds=settings.usage_rollup_interval_seconds,
        ),
        runtime_limits=SystemSettingsRuntimeLimits(
            agent_mem_limit=settings.agent_mem_limit,
            agent_cpus=settings.agent_cpus,
            worker_concurrency=settings.worker_concurrency,
            agent_image=settings.agent_image,
        ),
        application=SystemSettingsApplication(
            cors_origins=settings.cors_origins,
            recent_review_limit=settings.recent_review_limit,
        ),
        github_app=github_app,
        infrastructure=_infrastructure_section(infra, app_settings),
        updated_at=settings_row.updated_at,
    )


async def update_system_settings(
    conn: asyncpg.Connection,
    payload: SystemSettingsUpdate,
) -> SystemSettingsResponse:
    if payload.organization_name is not None:
        await OrganizationRepository(conn).update_name(
            DEFAULT_ORG_ID,
            payload.organization_name.strip(),
        )

    await OrganizationSettingsRepository(conn).update(
        organization_id=DEFAULT_ORG_ID,
        review_timeout_seconds=payload.review_timeout_seconds,
        opencode_agent=payload.opencode_agent,
        opencode_log_level=payload.opencode_log_level,
        default_system_prompt=payload.default_system_prompt,
        stale_review_grace_seconds=payload.stale_review_grace_seconds,
        analytics_rolling_days=payload.analytics_rolling_days,
        analytics_low_sample_threshold=payload.analytics_low_sample_threshold,
        analytics_backfill_days=payload.analytics_backfill_days,
        analytics_rollup_interval_seconds=payload.analytics_rollup_interval_seconds,
        usage_rollup_window_days=payload.usage_rollup_window_days,
        usage_rollup_interval_seconds=payload.usage_rollup_interval_seconds,
        session_ttl_seconds=payload.session_ttl_seconds,
        frontend_url=payload.frontend_url,
        public_api_url=payload.public_api_url,
        agent_mem_limit=payload.agent_mem_limit,
        agent_cpus=payload.agent_cpus,
        worker_concurrency=payload.worker_concurrency,
        agent_image=payload.agent_image,
        cors_origins=payload.cors_origins,
        recent_review_limit=payload.recent_review_limit,
    )
    invalidate_system_settings_cache()
    return await get_system_settings_response(conn)


async def upsert_github_app_settings(
    conn: asyncpg.Connection,
    payload: SystemGithubAppUpdate,
) -> SystemSettingsResponse:
    existing = await OrganizationGithubAppRepository(conn).get()
    private_key_encrypted = ""
    webhook_secret_encrypted = ""
    if existing:
        private_key_encrypted = existing.github_app_private_key_encrypted
        webhook_secret_encrypted = existing.github_app_webhook_secret_encrypted

    if payload.github_app_private_key.strip():
        private_key_encrypted = encrypt_secret(payload.github_app_private_key.strip())
    elif not existing:
        msg = "github_app_private_key is required for initial configuration"
        raise ValueError(msg)

    if payload.github_app_webhook_secret.strip():
        webhook_secret_encrypted = encrypt_secret(
            payload.github_app_webhook_secret.strip()
        )

    await OrganizationGithubAppRepository(conn).upsert(
        github_app_id=payload.github_app_id.strip(),
        github_app_slug=payload.github_app_slug.strip(),
        github_app_private_key_encrypted=private_key_encrypted,
        github_app_webhook_secret_encrypted=webhook_secret_encrypted,
    )
    invalidate_system_settings_cache()
    return await get_system_settings_response(conn)
