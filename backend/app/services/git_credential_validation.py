from __future__ import annotations

from coreview_shared.git.azure_devops import parse_repo_full_name
from coreview_shared.git.models import GitConfigValidationResult

from app.config import ReviewRuntimeConfig
from app.providers.factory import build_git_provider
from app.repositories.repo_integrations import RepoIntegrationRow
from app.schemas.repo_integration import RepoIntegrationCreate, RepoIntegrationUpdate


def _infer_ado_org_project(git_provider: str, repo_full_name: str) -> tuple[str, str]:
    if git_provider != "azure-devops":
        return "", ""
    trimmed = repo_full_name.strip()
    if not trimmed:
        return "", ""
    organization, project, _repo = parse_repo_full_name(trimmed)
    return organization, project


class GitCredentialValidationError(ValueError):
    def __init__(self, result: GitConfigValidationResult) -> None:
        self.result = result
        super().__init__(result.message or "Git credential validation failed")


def _runtime_from_values(
    *,
    git_provider: str,
    repo_full_name: str,
    github_token: str = "",
    ado_organization: str = "",
    ado_project: str = "",
    ado_pat: str = "",
    gitlab_base_url: str = "",
    gitlab_token: str = "",
    bitbucket_token: str = "",
    bitbucket_dc_base_url: str = "",
    bitbucket_dc_token: str = "",
) -> ReviewRuntimeConfig:
    ado_organization, ado_project = _infer_ado_org_project(git_provider, repo_full_name)
    return ReviewRuntimeConfig(
        git_provider=git_provider,
        github_webhook_secret="",
        github_token=github_token,
        ado_organization=ado_organization,
        ado_project=ado_project,
        ado_pat=ado_pat,
        gitlab_base_url=gitlab_base_url,
        gitlab_token=gitlab_token,
        llm_provider_id="",
        llm_base_url="",
        llm_api_token="",
        llm_model="",
        bitbucket_token=bitbucket_token,
        bitbucket_dc_base_url=bitbucket_dc_base_url,
        bitbucket_dc_token=bitbucket_dc_token,
    )


def merge_effective_git_config(
    *,
    current: RepoIntegrationRow | None,
    payload: RepoIntegrationCreate | RepoIntegrationUpdate,
) -> ReviewRuntimeConfig:
    if current is None:
        assert isinstance(payload, RepoIntegrationCreate)
        return _runtime_from_values(
            git_provider=payload.git_provider,
            repo_full_name=payload.repo_full_name,
            github_token=payload.github_token,
            ado_pat=payload.ado_pat,
            gitlab_base_url=payload.gitlab_base_url,
            gitlab_token=payload.gitlab_token,
            bitbucket_token=payload.bitbucket_token,
            bitbucket_dc_base_url=payload.bitbucket_dc_base_url,
            bitbucket_dc_token=payload.bitbucket_dc_token,
        )

    assert isinstance(payload, RepoIntegrationUpdate)
    data = payload.model_dump(exclude_unset=True)
    git_provider = data.get("git_provider", current.git_provider)
    repo_full_name = data.get("repo_full_name", current.repo_full_name)

    def _token(field: str, stored: str) -> str:
        if field not in data:
            return stored
        value = data[field]
        return "" if value is None else str(value)

    return _runtime_from_values(
        git_provider=git_provider,
        repo_full_name=repo_full_name,
        github_token=_token("github_token", current.github_token),
        ado_pat=_token("ado_pat", current.ado_pat),
        gitlab_base_url=data.get("gitlab_base_url", current.gitlab_base_url) or "",
        gitlab_token=_token("gitlab_token", current.gitlab_token),
        bitbucket_token=_token("bitbucket_token", current.bitbucket_token),
        bitbucket_dc_base_url=data.get(
            "bitbucket_dc_base_url", current.bitbucket_dc_base_url
        )
        or "",
        bitbucket_dc_token=_token("bitbucket_dc_token", current.bitbucket_dc_token),
    )


_CREDENTIAL_FIELDS = frozenset(
    {
        "git_provider",
        "repo_full_name",
        "github_token",
        "gitlab_token",
        "gitlab_base_url",
        "ado_pat",
        "ado_organization",
        "ado_project",
        "bitbucket_token",
        "bitbucket_dc_token",
        "bitbucket_dc_base_url",
    }
)


def credentials_or_repo_changed(
    current: RepoIntegrationRow,
    payload: RepoIntegrationUpdate,
) -> bool:
    data = payload.model_dump(exclude_unset=True)
    if not _CREDENTIAL_FIELDS.intersection(data):
        return False
    for field in (
        "github_token",
        "gitlab_token",
        "ado_pat",
        "bitbucket_token",
        "bitbucket_dc_token",
    ):
        if field in data and data[field] == "":
            return True
    return True


def merge_create_with_current_for_validation(
    current: RepoIntegrationRow,
    payload: RepoIntegrationCreate,
) -> ReviewRuntimeConfig:
    def _pick(create_value: str, stored: str) -> str:
        return create_value if create_value.strip() else stored

    git_provider = payload.git_provider or current.git_provider
    repo_full_name = (
        payload.repo_full_name
        if payload.repo_full_name is not None
        else current.repo_full_name
    )
    return _runtime_from_values(
        git_provider=git_provider,
        repo_full_name=repo_full_name,
        github_token=_pick(payload.github_token, current.github_token),
        ado_pat=_pick(payload.ado_pat, current.ado_pat),
        gitlab_base_url=payload.gitlab_base_url.strip()
        if payload.gitlab_base_url.strip()
        else current.gitlab_base_url,
        gitlab_token=_pick(payload.gitlab_token, current.gitlab_token),
        bitbucket_token=_pick(payload.bitbucket_token, current.bitbucket_token),
        bitbucket_dc_base_url=payload.bitbucket_dc_base_url.strip()
        if payload.bitbucket_dc_base_url.strip()
        else current.bitbucket_dc_base_url,
        bitbucket_dc_token=_pick(
            payload.bitbucket_dc_token, current.bitbucket_dc_token
        ),
    )


def _resolve_repo_full_name(
    *,
    current: RepoIntegrationRow | None,
    payload: RepoIntegrationCreate | RepoIntegrationUpdate,
) -> str:
    if current is None:
        assert isinstance(payload, RepoIntegrationCreate)
        return payload.repo_full_name
    assert isinstance(payload, RepoIntegrationUpdate)
    data = payload.model_dump(exclude_unset=True)
    return data.get("repo_full_name", current.repo_full_name)


async def validate_git_credentials_for_integration(
    *,
    current: RepoIntegrationRow | None = None,
    payload: RepoIntegrationCreate | RepoIntegrationUpdate,
) -> GitConfigValidationResult:
    runtime = merge_effective_git_config(current=current, payload=payload)
    git = build_git_provider(runtime)
    repo_full_name = _resolve_repo_full_name(current=current, payload=payload)
    result = await git.validate_git_config(repo_full_name.strip())
    if not result.ok:
        raise GitCredentialValidationError(result)
    return result
