from datetime import datetime

from pydantic import BaseModel, Field


class SystemSettingsGeneral(BaseModel):
    organization_name: str
    frontend_url: str
    public_api_url: str
    session_ttl_seconds: int


class SystemSettingsReview(BaseModel):
    review_timeout_seconds: int
    opencode_agent: str
    opencode_log_level: str
    default_system_prompt: str
    stale_review_grace_seconds: int


class SystemSettingsAnalytics(BaseModel):
    analytics_rolling_days: int
    analytics_low_sample_threshold: int
    analytics_backfill_days: int
    analytics_rollup_interval_seconds: int
    usage_rollup_window_days: int
    usage_rollup_interval_seconds: int


class SystemSettingsRuntimeLimits(BaseModel):
    agent_mem_limit: str
    agent_cpus: float
    worker_concurrency: int
    agent_image: str


class SystemSettingsApplication(BaseModel):
    cors_origins: list[str]
    recent_review_limit: int


class SystemSettingsGithubApp(BaseModel):
    configured: bool
    github_app_id: str
    github_app_slug: str
    private_key_configured: bool
    webhook_secret_configured: bool


class SystemSettingsInfrastructure(BaseModel):
    runtime_provider: str
    workspace_root: str
    docker_host: str
    agent_network: str
    k8s_namespace: str
    k8s_run_namespace: str
    k8s_installation_ref: str
    k8s_runtime_policy_ref: str
    k8s_scaling_policy_ref: str
    auth_enabled: bool
    bootstrap_org_admin_email: str
    metrics_enabled: bool
    metrics_bind_host: str
    metrics_bind_port: int
    static_dir: str
    app_version: str


class SystemSettingsResponse(BaseModel):
    general: SystemSettingsGeneral
    review: SystemSettingsReview
    analytics: SystemSettingsAnalytics
    runtime_limits: SystemSettingsRuntimeLimits
    application: SystemSettingsApplication
    github_app: SystemSettingsGithubApp
    infrastructure: SystemSettingsInfrastructure
    updated_at: datetime


class SystemSettingsUpdate(BaseModel):
    organization_name: str | None = Field(default=None, max_length=128)
    frontend_url: str | None = Field(default=None, max_length=512)
    public_api_url: str | None = Field(default=None, max_length=512)
    session_ttl_seconds: int | None = Field(default=None, ge=60, le=2_592_000)
    review_timeout_seconds: int | None = Field(default=None, ge=60, le=7200)
    opencode_agent: str | None = Field(default=None, max_length=64)
    opencode_log_level: str | None = Field(default=None, max_length=16)
    default_system_prompt: str | None = Field(default=None, max_length=16384)
    stale_review_grace_seconds: int | None = Field(default=None, ge=0, le=3600)
    analytics_rolling_days: int | None = Field(default=None, ge=1, le=90)
    analytics_low_sample_threshold: int | None = Field(default=None, ge=1, le=1000)
    analytics_backfill_days: int | None = Field(default=None, ge=1, le=365)
    analytics_rollup_interval_seconds: int | None = Field(
        default=None, ge=60, le=604_800
    )
    usage_rollup_window_days: int | None = Field(default=None, ge=1, le=365)
    usage_rollup_interval_seconds: int | None = Field(default=None, ge=60, le=604_800)
    agent_mem_limit: str | None = Field(default=None, max_length=16)
    agent_cpus: float | None = Field(default=None, ge=0.1, le=32.0)
    worker_concurrency: int | None = Field(default=None, ge=1, le=32)
    agent_image: str | None = Field(default=None, max_length=256)
    cors_origins: list[str] | None = None
    recent_review_limit: int | None = Field(default=None, ge=1, le=50)


class SystemGithubAppUpdate(BaseModel):
    github_app_id: str = Field(max_length=64)
    github_app_slug: str = Field(max_length=128)
    github_app_private_key: str = Field(
        default="",
        description="Omit or empty to keep existing private key",
    )
    github_app_webhook_secret: str = Field(
        default="",
        description="Omit or empty to keep existing webhook secret",
    )
