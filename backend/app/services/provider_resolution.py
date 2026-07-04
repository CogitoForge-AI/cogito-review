import json
import logging
from pathlib import Path
from uuid import UUID

from coreview_shared.providers import ProviderBundle

from app.config import CodeReviewSettings, ReviewRuntimeConfig, get_code_review_settings
from app.paths import opencode_generated_config_path
from app.providers.factory import build_providers
from app.providers.opencode_config import build_opencode_config_from_llm_providers
from app.repositories.llm_providers import LlmProviderRepository, LlmProviderRow
from app.repositories.organizations import OrganizationRepository
from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.repositories.teams import TeamRepository
from app.services.git_credentials import ResolvedGitCredentials, resolve_git_credentials
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)


async def resolve_repo_integration(
    conn,
    repo_full_name: str,
    *,
    integration_id: UUID | None = None,
    team_id: UUID | None = None,
) -> RepoIntegrationRow | None:
    repo = RepoIntegrationRepository(conn)
    if integration_id is not None:
        return await repo.get(integration_id)
    return await repo.resolve_for_repo(repo_full_name, team_id=team_id)


async def resolve_llm_provider_for_repo(
    conn,
    repo_integration: RepoIntegrationRow,
) -> LlmProviderRow | None:
    team = await TeamRepository(conn).get(repo_integration.team_id)
    if team is None:
        return None
    organization_id = team.organization_id
    llm_repo = LlmProviderRepository(conn)
    if repo_integration.llm_provider_id:
        row = await llm_repo.get(repo_integration.llm_provider_id)
        if row is not None and row.enabled and row.organization_id == organization_id:
            return row
    return await llm_repo.get_default(organization_id=organization_id)


async def resolve_llm_provider_by_id(
    conn,
    llm_provider_id: UUID,
) -> LlmProviderRow | None:
    return await LlmProviderRepository(conn).get(llm_provider_id)


def build_review_runtime_config(
    repo_integration: RepoIntegrationRow,
    llm_provider: LlmProviderRow,
    *,
    git_credentials: ResolvedGitCredentials,
) -> ReviewRuntimeConfig:
    gitlab_base_url = repo_integration.gitlab_base_url.strip()
    if not gitlab_base_url:
        gitlab_base_url = git_credentials.gitlab_base_url
    bitbucket_dc_base_url = repo_integration.bitbucket_dc_base_url.strip()
    if not bitbucket_dc_base_url:
        bitbucket_dc_base_url = git_credentials.bitbucket_dc_base_url
    return ReviewRuntimeConfig(
        git_provider=repo_integration.git_provider,
        github_webhook_secret=repo_integration.github_webhook_secret,
        github_token=git_credentials.github_token,
        ado_organization=repo_integration.ado_organization,
        ado_project=repo_integration.ado_project,
        ado_pat=git_credentials.ado_pat,
        ado_use_bearer=git_credentials.ado_use_bearer,
        ado_webhook_username=repo_integration.ado_webhook_username,
        ado_webhook_password=repo_integration.ado_webhook_password,
        gitlab_base_url=gitlab_base_url,
        gitlab_token=git_credentials.gitlab_token,
        gitlab_webhook_secret=repo_integration.gitlab_webhook_secret,
        bitbucket_token=git_credentials.bitbucket_token,
        bitbucket_webhook_secret=repo_integration.bitbucket_webhook_secret,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_token=git_credentials.bitbucket_dc_token,
        bitbucket_dc_webhook_username=repo_integration.bitbucket_dc_webhook_username,
        bitbucket_dc_webhook_password=repo_integration.bitbucket_dc_webhook_password,
        llm_provider_id=llm_provider.provider_id,
        llm_base_url=llm_provider.base_url,
        llm_api_token=llm_provider.api_token,
        llm_model=llm_provider.model,
        opencode_model=llm_provider.opencode_model,
    )


async def build_review_runtime_config_for_integration(
    conn,
    repo_integration: RepoIntegrationRow,
    llm_provider: LlmProviderRow,
) -> ReviewRuntimeConfig:
    git_credentials = await resolve_git_credentials(conn, repo_integration)
    return build_review_runtime_config(
        repo_integration,
        llm_provider,
        git_credentials=git_credentials,
    )


async def build_providers_for_repo(
    conn,
    repo_full_name: str,
    *,
    repo_integration_id: UUID | None = None,
    infra: CodeReviewSettings | None = None,
) -> ProviderBundle:
    repo_integration = await resolve_repo_integration(
        conn,
        repo_full_name,
        integration_id=repo_integration_id,
    )
    if repo_integration is None:
        msg = f"No repository integration configured for {repo_full_name}"
        raise ValueError(msg)
    llm_provider = await resolve_llm_provider_for_repo(conn, repo_integration)
    if llm_provider is None:
        msg = "No LLM provider configured"
        raise ValueError(msg)
    runtime = await build_review_runtime_config_for_integration(
        conn,
        repo_integration,
        llm_provider,
    )
    org_settings = await ensure_organization_settings(conn)
    return build_providers(runtime, infra=infra, org_settings=org_settings)


async def sync_opencode_config_from_db(
    conn,
    output_path: Path | None = None,
    infra: CodeReviewSettings | None = None,
) -> Path:
    infra = infra or get_code_review_settings()
    org_settings = await ensure_organization_settings(conn)
    org = await OrganizationRepository(conn).get_default()
    org_id = org.id if org else None
    llm_repo = LlmProviderRepository(conn)
    providers = [
        provider
        for provider in await llm_repo.list_all(organization_id=org_id)
        if provider.enabled
    ]
    default = await llm_repo.get_default(organization_id=org_id)
    config = build_opencode_config_from_llm_providers(
        providers,
        default,
        infra,
        opencode_agent=org_settings.opencode_agent,
    )
    path = output_path or opencode_generated_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    logger.info("Wrote OpenCode config with %d LLM provider(s)", len(providers))
    return path
