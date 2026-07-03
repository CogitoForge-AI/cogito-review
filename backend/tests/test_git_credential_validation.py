from dataclasses import replace
from uuid import uuid4

from app.repositories.repo_integrations import RepoIntegrationRow
from app.schemas.repo_integration import RepoIntegrationCreate, RepoIntegrationUpdate
from app.services.git_credential_validation import (
    _resolve_repo_full_name,
    credentials_or_repo_changed,
    merge_create_with_current_for_validation,
    merge_effective_git_config,
)


def _sample_row(**overrides) -> RepoIntegrationRow:
    base = RepoIntegrationRow(
        id=uuid4(),
        team_id=uuid4(),
        name="Sample",
        git_provider="github",
        repo_full_name="acme/app",
        llm_provider_id=None,
        github_webhook_secret="secret",
        github_token="stored-token",
        system_prompt="",
        enabled=True,
        ado_organization="",
        ado_project="",
        ado_pat="",
        ado_webhook_username="",
        ado_webhook_password="",
        gitlab_base_url="",
        gitlab_token="",
        gitlab_webhook_secret="",
        bitbucket_token="",
        bitbucket_webhook_secret="",
        bitbucket_dc_base_url="",
        bitbucket_dc_token="",
        bitbucket_dc_webhook_username="",
        bitbucket_dc_webhook_password="",
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        updated_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
    )
    return replace(base, **overrides)


def test_merge_effective_git_config_create() -> None:
    payload = RepoIntegrationCreate(
        git_provider="github",
        repo_full_name="acme/app",
        github_token="new-token",
    )
    runtime = merge_effective_git_config(current=None, payload=payload)
    assert runtime.github_token == "new-token"
    repo_full_name = _resolve_repo_full_name(current=None, payload=payload)
    assert repo_full_name == "acme/app"


def test_merge_effective_git_config_update_keeps_token() -> None:
    current = _sample_row()
    payload = RepoIntegrationUpdate(name="Renamed")
    runtime = merge_effective_git_config(current=current, payload=payload)
    assert runtime.github_token == "stored-token"


def test_merge_effective_git_config_update_replaces_token() -> None:
    current = _sample_row()
    payload = RepoIntegrationUpdate(github_token="rotated")
    runtime = merge_effective_git_config(current=current, payload=payload)
    assert runtime.github_token == "rotated"


def test_merge_create_with_current_for_validation() -> None:
    current = _sample_row(github_token="stored-token")
    payload = RepoIntegrationCreate(
        git_provider="github",
        repo_full_name="acme/app",
        github_token="",
    )
    runtime = merge_create_with_current_for_validation(current, payload)
    assert runtime.github_token == "stored-token"


def test_credentials_or_repo_changed_name_only() -> None:
    current = _sample_row()
    payload = RepoIntegrationUpdate(name="Renamed")
    assert credentials_or_repo_changed(current, payload) is False


def test_credentials_or_repo_changed_token() -> None:
    current = _sample_row()
    payload = RepoIntegrationUpdate(github_token="new")
    assert credentials_or_repo_changed(current, payload) is True


def test_credentials_or_repo_changed_clear_token() -> None:
    current = _sample_row()
    payload = RepoIntegrationUpdate(github_token="")
    assert credentials_or_repo_changed(current, payload) is True
