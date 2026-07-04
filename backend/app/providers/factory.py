from functools import lru_cache

from coreview_shared.git.factory import (
    build_ci_provider,
    build_git_ci_bundle,
    build_git_provider,
)
from coreview_shared.providers import ProviderBundle
from coreview_shared.runtime.docker.provider import DockerRuntimeProvider
from coreview_shared.runtime.k8s.provider import K8sRuntimeProvider
from coreview_shared.runtime.protocol import RuntimeProvider

from app.config import (
    CodeReviewSettings,
    ReviewRuntimeConfig,
    Settings,
    get_code_review_settings,
    get_settings,
)
from app.services.system_settings import OrganizationSettingsRowProxy

_RUNTIME_PROVIDERS: dict[str, type] = {
    "docker": DockerRuntimeProvider,
    "k8s": K8sRuntimeProvider,
}


def _build_runtime(
    cfg: CodeReviewSettings,
    database_url: str,
    org_settings: OrganizationSettingsRowProxy,
) -> RuntimeProvider:
    runtime_cls = _RUNTIME_PROVIDERS.get(cfg.runtime_provider)
    if runtime_cls is None:
        msg = f"Unsupported runtime provider: {cfg.runtime_provider}"
        raise NotImplementedError(msg)

    if runtime_cls is DockerRuntimeProvider:
        return DockerRuntimeProvider(
            workspace_root=cfg.workspace_root,
            docker_host=cfg.docker_host or None,
            agent_image=org_settings.agent_image,
            agent_network=(cfg.agent_network or "").strip() or None,
            database_url=database_url,
            agent_mem_limit=org_settings.agent_mem_limit,
            agent_cpus=org_settings.agent_cpus,
        )

    return K8sRuntimeProvider(
        workspace_root=cfg.workspace_root,
        agent_image=org_settings.agent_image,
        database_url=database_url,
        k8s_namespace=cfg.k8s_run_namespace or cfg.k8s_namespace,
        k8s_agent_config_configmap=cfg.k8s_agent_config_configmap,
        kubeconfig_path=cfg.k8s_kubeconfig_path,
    )


def build_runtime_provider(
    infra: CodeReviewSettings | None = None,
    *,
    app_settings: Settings | None = None,
    org_settings: OrganizationSettingsRowProxy | None = None,
) -> RuntimeProvider:
    cfg = infra or get_code_review_settings()
    db_settings = app_settings or get_settings()
    if org_settings is None:
        msg = "org_settings is required to build runtime provider"
        raise ValueError(msg)
    return _build_runtime(cfg, db_settings.database_url, org_settings)


def build_providers(
    runtime: ReviewRuntimeConfig,
    *,
    infra: CodeReviewSettings | None = None,
    app_settings: Settings | None = None,
    org_settings: OrganizationSettingsRowProxy | None = None,
) -> ProviderBundle:
    cfg = infra or get_code_review_settings()
    db_settings = app_settings or get_settings()
    if org_settings is None:
        msg = "org_settings is required to build providers"
        raise ValueError(msg)

    bundle = build_git_ci_bundle(runtime)
    runtime_provider = _build_runtime(cfg, db_settings.database_url, org_settings)
    return ProviderBundle(git=bundle.git, ci=bundle.ci, runtime=runtime_provider)


@lru_cache
def get_runtime_provider() -> RuntimeProvider:
    msg = (
        "get_runtime_provider() is deprecated; "
        "use build_runtime_provider with org_settings"
    )
    raise RuntimeError(msg)


__all__ = [
    "build_ci_provider",
    "build_git_provider",
    "build_providers",
    "build_runtime_provider",
    "get_runtime_provider",
]
