from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from coreview_shared.git.azure_devops import AzureDevOpsProvider
from coreview_shared.git.bitbucket_cloud import BitbucketCloudProvider
from coreview_shared.git.bitbucket_dc import BitbucketDataCenterProvider
from coreview_shared.git.github import GitHubProvider
from coreview_shared.git.gitlab import GitLabProvider


def _mock_client(*responses: tuple[int, dict | list | str, dict | None]):
    client = AsyncMock()
    queue = list(responses)

    async def get_side_effect(url, **kwargs):
        if not queue:
            msg = "No mock responses left"
            raise RuntimeError(msg)
        status, body, headers = queue.pop(0)
        response = MagicMock()
        response.status_code = status
        if isinstance(body, str):
            response.json = MagicMock(side_effect=ValueError("not json"))
            response.text = body
        else:
            response.json.return_value = body
            response.text = ""
        response.headers = headers or {}
        return response

    client.get = AsyncMock(side_effect=get_side_effect)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None
    return client


@pytest.mark.asyncio
async def test_github_validate_git_config_token_missing() -> None:
    provider = GitHubProvider(token="")
    result = await provider.validate_git_config("acme/repo")
    assert result.ok is False
    assert result.error_code == "token_missing"


@pytest.mark.asyncio
async def test_github_validate_git_config_auth_failed() -> None:
    provider = GitHubProvider(token="bad")
    client = _mock_client((401, {}, None))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("acme/repo")
    assert result.ok is False
    assert result.error_code in {"auth_failed", "token_expired"}


@pytest.mark.asyncio
async def test_github_validate_git_config_catch_all_success() -> None:
    provider = GitHubProvider(token="tok")
    client = _mock_client((200, {"login": "alice"}, {"X-OAuth-Scopes": "repo"}))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("")
    assert result.ok is True


@pytest.mark.asyncio
async def test_github_validate_git_config_repo_not_accessible() -> None:
    provider = GitHubProvider(token="tok")
    client = _mock_client(
        (200, {"login": "alice"}, {"X-OAuth-Scopes": "repo"}),
        (404, {}, None),
    )
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("acme/missing")
    assert result.ok is False
    assert result.error_code == "repo_not_accessible"


@pytest.mark.asyncio
async def test_github_validate_git_config_full_success() -> None:
    provider = GitHubProvider(token="tok")
    client = _mock_client(
        (200, {"login": "alice"}, {"X-OAuth-Scopes": "repo"}),
        (200, {"default_branch": "main"}, None),
        (200, [], None),
        (200, {"object": {"sha": "abc123"}}, None),
    )
    with (
        patch("httpx.AsyncClient", return_value=client),
        patch(
            "coreview_shared.ci.github.GitHubCIProvider.get_ci_summary",
            new=AsyncMock(return_value="- check: completed/success"),
        ),
    ):
        result = await provider.validate_git_config("acme/repo")
    assert result.ok is True


@pytest.mark.asyncio
async def test_gitlab_validate_git_config_token_expired() -> None:
    provider = GitLabProvider(token="bad")
    client = _mock_client((401, {}, None))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("group/project")
    assert result.ok is False
    assert result.error_code == "token_expired"


@pytest.mark.asyncio
async def test_gitlab_validate_git_config_catch_all_success() -> None:
    provider = GitLabProvider(token="tok")
    client = _mock_client((200, {"username": "alice"}, None))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("")
    assert result.ok is True


@pytest.mark.asyncio
async def test_gitlab_validate_git_config_repo_forbidden() -> None:
    provider = GitLabProvider(token="tok")
    client = _mock_client(
        (200, {"username": "alice"}, None),
        (403, {}, None),
    )
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("group/private")
    assert result.ok is False
    assert result.error_code == "repo_not_accessible"


@pytest.mark.asyncio
async def test_azure_devops_validate_git_config_missing_pat() -> None:
    provider = AzureDevOpsProvider(pat="")
    result = await provider.validate_git_config("contoso/engineering/web-app")
    assert result.ok is False
    assert result.error_code == "token_missing"


@pytest.mark.asyncio
async def test_azure_devops_validate_git_config_success() -> None:
    provider = AzureDevOpsProvider(
        pat="pat",
        organization="contoso",
        project="engineering",
    )
    client = _mock_client(
        (200, {"authenticatedUser": {}}, None),
        (200, {"id": "repo-id"}, None),
        (200, {"value": []}, None),
    )
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("contoso/engineering/web-app")
    assert result.ok is True


@pytest.mark.asyncio
async def test_bitbucket_cloud_validate_git_config_auth_failed() -> None:
    provider = BitbucketCloudProvider(token="bad")
    client = _mock_client((401, {}, None))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("acme/repo")
    assert result.ok is False


@pytest.mark.asyncio
async def test_bitbucket_cloud_validate_git_config_catch_all() -> None:
    provider = BitbucketCloudProvider(token="tok")
    client = _mock_client((200, {"username": "alice"}, None))
    with patch("httpx.AsyncClient", return_value=client):
        result = await provider.validate_git_config("")
    assert result.ok is True


@pytest.mark.asyncio
async def test_bitbucket_dc_validate_git_config_missing_base_url() -> None:
    provider = BitbucketDataCenterProvider(token="tok", base_url="")
    result = await provider.validate_git_config("ACME/repo")
    assert result.ok is False
    assert result.error_code == "invalid_config"


@pytest.mark.asyncio
async def test_bitbucket_dc_validate_git_config_success() -> None:
    provider = BitbucketDataCenterProvider(
        token="tok",
        base_url="https://bitbucket.example.com",
    )
    client = _mock_client(
        (200, {"values": []}, None),
        (200, {"latestCommit": "abc123"}, None),
        (200, {"values": []}, None),
    )
    with (
        patch("httpx.AsyncClient", return_value=client),
        patch(
            "coreview_shared.ci.bitbucket_dc.BitbucketDataCenterCIProvider.get_ci_summary",
            new=AsyncMock(return_value="- build: SUCCESS"),
        ),
    ):
        result = await provider.validate_git_config("ACME/repo")
    assert result.ok is True
