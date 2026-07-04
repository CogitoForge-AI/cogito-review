from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import asyncpg

from app.repositories.organizations import DEFAULT_ORG_ID

_SETTINGS_SELECT = """
    organization_id,
    review_timeout_seconds, opencode_agent, opencode_log_level,
    default_system_prompt, stale_review_grace_seconds,
    analytics_rolling_days, analytics_low_sample_threshold,
    analytics_backfill_days, analytics_rollup_interval_seconds,
    usage_rollup_window_days, usage_rollup_interval_seconds,
    session_ttl_seconds, frontend_url, public_api_url,
    agent_mem_limit, agent_cpus, worker_concurrency,
    agent_image, cors_origins, recent_review_limit,
    created_at, updated_at
"""

_GITHUB_APP_SELECT = """
    organization_id,
    github_app_id, github_app_slug,
    github_app_private_key_encrypted, github_app_webhook_secret_encrypted,
    created_at, updated_at
"""


@dataclass(frozen=True, slots=True)
class OrganizationSettingsRow:
    organization_id: UUID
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
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OrganizationGithubAppRow:
    organization_id: UUID
    github_app_id: str
    github_app_slug: str
    github_app_private_key_encrypted: str
    github_app_webhook_secret_encrypted: str
    created_at: datetime
    updated_at: datetime


class OrganizationSettingsRepository:
    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def get(
        self,
        organization_id: UUID = DEFAULT_ORG_ID,
    ) -> OrganizationSettingsRow:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_SETTINGS_SELECT}
            FROM organization_settings
            WHERE organization_id = $1
            """,
            organization_id,
        )
        if row is None:
            msg = f"organization_settings not found for {organization_id}"
            raise LookupError(msg)
        return _row_to_settings(row)

    async def update(
        self,
        *,
        organization_id: UUID = DEFAULT_ORG_ID,
        review_timeout_seconds: int | None = None,
        opencode_agent: str | None = None,
        opencode_log_level: str | None = None,
        default_system_prompt: str | None = None,
        stale_review_grace_seconds: int | None = None,
        analytics_rolling_days: int | None = None,
        analytics_low_sample_threshold: int | None = None,
        analytics_backfill_days: int | None = None,
        analytics_rollup_interval_seconds: int | None = None,
        usage_rollup_window_days: int | None = None,
        usage_rollup_interval_seconds: int | None = None,
        session_ttl_seconds: int | None = None,
        frontend_url: str | None = None,
        public_api_url: str | None = None,
        agent_mem_limit: str | None = None,
        agent_cpus: float | None = None,
        worker_concurrency: int | None = None,
        agent_image: str | None = None,
        cors_origins: list[str] | None = None,
        recent_review_limit: int | None = None,
    ) -> OrganizationSettingsRow:
        row = await self._conn.fetchrow(
            f"""
            UPDATE organization_settings
            SET
                review_timeout_seconds = COALESCE($2, review_timeout_seconds),
                opencode_agent = COALESCE($3, opencode_agent),
                opencode_log_level = COALESCE($4, opencode_log_level),
                default_system_prompt = COALESCE($5, default_system_prompt),
                stale_review_grace_seconds = COALESCE($6, stale_review_grace_seconds),
                analytics_rolling_days = COALESCE($7, analytics_rolling_days),
                analytics_low_sample_threshold = COALESCE(
                    $8, analytics_low_sample_threshold
                ),
                analytics_backfill_days = COALESCE($9, analytics_backfill_days),
                analytics_rollup_interval_seconds = COALESCE(
                    $10, analytics_rollup_interval_seconds
                ),
                usage_rollup_window_days = COALESCE($11, usage_rollup_window_days),
                usage_rollup_interval_seconds = COALESCE(
                    $12, usage_rollup_interval_seconds
                ),
                session_ttl_seconds = COALESCE($13, session_ttl_seconds),
                frontend_url = COALESCE($14, frontend_url),
                public_api_url = COALESCE($15, public_api_url),
                agent_mem_limit = COALESCE($16, agent_mem_limit),
                agent_cpus = COALESCE($17, agent_cpus),
                worker_concurrency = COALESCE($18, worker_concurrency),
                agent_image = COALESCE($19, agent_image),
                cors_origins = COALESCE($20, cors_origins),
                recent_review_limit = COALESCE($21, recent_review_limit),
                updated_at = now()
            WHERE organization_id = $1
            RETURNING {_SETTINGS_SELECT}
            """,
            organization_id,
            review_timeout_seconds,
            opencode_agent,
            opencode_log_level,
            default_system_prompt,
            stale_review_grace_seconds,
            analytics_rolling_days,
            analytics_low_sample_threshold,
            analytics_backfill_days,
            analytics_rollup_interval_seconds,
            usage_rollup_window_days,
            usage_rollup_interval_seconds,
            session_ttl_seconds,
            frontend_url,
            public_api_url,
            agent_mem_limit,
            agent_cpus,
            worker_concurrency,
            agent_image,
            cors_origins,
            recent_review_limit,
        )
        if row is None:
            msg = f"organization_settings not found for {organization_id}"
            raise LookupError(msg)
        return _row_to_settings(row)


class OrganizationGithubAppRepository:
    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def get(
        self,
        organization_id: UUID = DEFAULT_ORG_ID,
    ) -> OrganizationGithubAppRow | None:
        row = await self._conn.fetchrow(
            f"""
            SELECT {_GITHUB_APP_SELECT}
            FROM organization_github_app
            WHERE organization_id = $1
            """,
            organization_id,
        )
        return _row_to_github_app(row) if row else None

    async def upsert(
        self,
        *,
        organization_id: UUID = DEFAULT_ORG_ID,
        github_app_id: str,
        github_app_slug: str,
        github_app_private_key_encrypted: str,
        github_app_webhook_secret_encrypted: str,
    ) -> OrganizationGithubAppRow:
        row = await self._conn.fetchrow(
            f"""
            INSERT INTO organization_github_app (
                organization_id,
                github_app_id, github_app_slug,
                github_app_private_key_encrypted,
                github_app_webhook_secret_encrypted
            ) VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (organization_id) DO UPDATE SET
                github_app_id = EXCLUDED.github_app_id,
                github_app_slug = EXCLUDED.github_app_slug,
                github_app_private_key_encrypted = CASE
                    WHEN EXCLUDED.github_app_private_key_encrypted <> ''
                    THEN EXCLUDED.github_app_private_key_encrypted
                    ELSE organization_github_app.github_app_private_key_encrypted
                END,
                github_app_webhook_secret_encrypted = CASE
                    WHEN EXCLUDED.github_app_webhook_secret_encrypted <> ''
                    THEN EXCLUDED.github_app_webhook_secret_encrypted
                    ELSE organization_github_app.github_app_webhook_secret_encrypted
                END,
                updated_at = now()
            RETURNING {_GITHUB_APP_SELECT}
            """,
            organization_id,
            github_app_id,
            github_app_slug,
            github_app_private_key_encrypted,
            github_app_webhook_secret_encrypted,
        )
        return _row_to_github_app(row)

    async def delete(self, organization_id: UUID = DEFAULT_ORG_ID) -> None:
        await self._conn.execute(
            "DELETE FROM organization_github_app WHERE organization_id = $1",
            organization_id,
        )


def _row_to_settings(row: asyncpg.Record) -> OrganizationSettingsRow:
    cors = row["cors_origins"]
    return OrganizationSettingsRow(
        organization_id=row["organization_id"],
        review_timeout_seconds=row["review_timeout_seconds"],
        opencode_agent=row["opencode_agent"],
        opencode_log_level=row["opencode_log_level"],
        default_system_prompt=row["default_system_prompt"],
        stale_review_grace_seconds=row["stale_review_grace_seconds"],
        analytics_rolling_days=row["analytics_rolling_days"],
        analytics_low_sample_threshold=row["analytics_low_sample_threshold"],
        analytics_backfill_days=row["analytics_backfill_days"],
        analytics_rollup_interval_seconds=row["analytics_rollup_interval_seconds"],
        usage_rollup_window_days=row["usage_rollup_window_days"],
        usage_rollup_interval_seconds=row["usage_rollup_interval_seconds"],
        session_ttl_seconds=row["session_ttl_seconds"],
        frontend_url=row["frontend_url"],
        public_api_url=row["public_api_url"],
        agent_mem_limit=row["agent_mem_limit"],
        agent_cpus=float(row["agent_cpus"]),
        worker_concurrency=row["worker_concurrency"],
        agent_image=row["agent_image"],
        cors_origins=list(cors) if cors else [],
        recent_review_limit=row["recent_review_limit"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_github_app(row: asyncpg.Record) -> OrganizationGithubAppRow:
    return OrganizationGithubAppRow(
        organization_id=row["organization_id"],
        github_app_id=row["github_app_id"],
        github_app_slug=row["github_app_slug"],
        github_app_private_key_encrypted=row["github_app_private_key_encrypted"],
        github_app_webhook_secret_encrypted=row["github_app_webhook_secret_encrypted"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
