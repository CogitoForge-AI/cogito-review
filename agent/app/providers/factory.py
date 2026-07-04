from coreview_shared.git.factory import build_ci_provider, build_git_provider
from coreview_shared.providers import ProviderBundle

from app.config import AgentSettings, get_agent_settings


def build_providers(
    *,
    github_token: str = "",
    git_provider: str = "github",
    ado_pat: str = "",
    ado_organization: str = "",
    ado_project: str = "",
    ado_use_bearer: bool = False,
    gitlab_token: str = "",
    gitlab_base_url: str = "",
    bitbucket_token: str = "",
    bitbucket_dc_token: str = "",
    bitbucket_dc_base_url: str = "",
) -> ProviderBundle:
    from coreview_shared.git.runtime_config import ReviewRuntimeConfig

    runtime = ReviewRuntimeConfig(
        git_provider=git_provider,
        github_webhook_secret="",
        github_token=github_token,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_pat=ado_pat,
        ado_use_bearer=ado_use_bearer,
        gitlab_base_url=gitlab_base_url,
        gitlab_token=gitlab_token,
        bitbucket_token=bitbucket_token,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_token=bitbucket_dc_token,
        llm_provider_id="",
        llm_base_url="",
        llm_api_token="",
        llm_model="",
    )
    git = build_git_provider(runtime)
    ci = build_ci_provider(runtime)
    return ProviderBundle(git=git, ci=ci)


def build_providers_from_env(
    settings: AgentSettings | None = None,
) -> ProviderBundle:
    cfg = settings or get_agent_settings()
    return build_providers(
        github_token=cfg.github_token,
        git_provider=cfg.git_provider,
        ado_pat=cfg.ado_pat,
        ado_organization=cfg.ado_organization,
        ado_project=cfg.ado_project,
        ado_use_bearer=cfg.ado_use_bearer,
        gitlab_token=cfg.gitlab_token,
        gitlab_base_url=cfg.gitlab_base_url,
        bitbucket_token=cfg.bitbucket_token,
        bitbucket_dc_token=cfg.bitbucket_dc_token,
        bitbucket_dc_base_url=cfg.bitbucket_dc_base_url,
    )
