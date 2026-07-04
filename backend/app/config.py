from functools import lru_cache

from coreview_shared.git.runtime_config import ReviewRuntimeConfig
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://app:app@localhost:5432/app?sslmode=disable"
    static_dir: str = "/app/static"
    app_version: str = Field(default="0.1.0", validation_alias="APP_VERSION")
    db_pool_min_size: int = 2
    db_pool_max_size: int = 10


class CodeReviewSettings(BaseSettings):
    """Infrastructure settings from COGITO_REVIEW_* env vars."""

    model_config = SettingsConfigDict(
        env_prefix="COGITO_REVIEW_",
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    celery_broker_url: str = "redis://localhost:6379/0"
    runtime_provider: str = "docker"
    workspace_root: str = "/workspaces"
    workspace_image: str = ""
    # Empty = auto-detect socket (macOS/Linux/Windows). See docker/client.py.
    docker_host: str = ""
    # Docker network for per-review agent containers (e.g. coreview in Compose).
    # Empty = publish OpenCode port to host (native worker dev).
    agent_network: str = ""
    # K8s runtime
    k8s_namespace: str = "cogito-review"
    k8s_run_namespace: str = ""
    k8s_kubeconfig_path: str = ""
    k8s_agent_config_configmap: str = "opencode-config"
    k8s_image_pull_secret: str = ""
    k8s_installation_ref: str = "main"
    k8s_runtime_policy_ref: str = "default"
    k8s_scaling_policy_ref: str = "default"
    agent_callback_url: str = "http://localhost:8000/api/v1/agent/review-events"
    agent_callback_secret: str = ""
    auth_enabled: bool = False
    secrets_encryption_key: str = ""
    session_secret: str = "change-me-in-production"
    bootstrap_org_admin_email: str = ""
    metrics_enabled: bool = True
    metrics_bind_host: str = "0.0.0.0"
    metrics_bind_port: int = 9090


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_code_review_settings() -> CodeReviewSettings:
    return CodeReviewSettings()


__all__ = [
    "CodeReviewSettings",
    "ReviewRuntimeConfig",
    "Settings",
    "get_code_review_settings",
    "get_settings",
]
