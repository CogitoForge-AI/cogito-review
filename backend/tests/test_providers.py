import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from coreview_shared.git.diff_lines import (
    filter_inline_comments,
    parse_commentable_lines,
)
from coreview_shared.git.github import HANDLED_WEBHOOK_ACTIONS, GitHubProvider
from coreview_shared.git.models import (
    InlineComment,
    InlineCommentsResult,
)
from coreview_shared.workspace.models import (
    PreparedWorkspace,
    Workspace,
    WorkspaceSpec,
)

from app.config import CodeReviewSettings, ReviewRuntimeConfig
from tests.helpers.org_settings import sample_org_settings


def test_github_webhook_signature_valid() -> None:
    secret = "test-secret"
    payload = b'{"action":"opened"}'
    signature = (
        "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    )
    provider = GitHubProvider(token="")
    assert provider.verify_webhook_signature(payload, signature, secret)


def test_github_webhook_signature_invalid() -> None:
    provider = GitHubProvider(token="")
    assert not provider.verify_webhook_signature(b"{}", "sha256=deadbeef", "secret")
    assert not provider.verify_webhook_signature(b"{}", None, "secret")
    assert not provider.verify_webhook_signature(b"{}", "sha256=abc", "")


def test_github_parse_webhook_valid() -> None:
    provider = GitHubProvider(token="")
    body = json.dumps(
        {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "head": {"sha": "abc123"},
                "html_url": "https://github.com/org/repo/pull/42",
            },
            "repository": {"full_name": "org/repo"},
        }
    ).encode()
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "delivery-1",
    }
    event = provider.parse_webhook(headers, body)
    assert event is not None
    assert event.repo_full_name == "org/repo"
    assert event.pr_number == 42
    assert event.head_sha == "abc123"
    assert event.delivery_id == "delivery-1"
    assert event.pr_url == "https://github.com/org/repo/pull/42"


def test_github_build_pr_url() -> None:
    provider = GitHubProvider(token="")
    assert provider.build_pr_url("org/repo", 42) == (
        "https://github.com/org/repo/pull/42"
    )


def test_github_build_blob_url() -> None:
    provider = GitHubProvider(token="")
    assert provider.build_blob_url("org/repo", "abc123", "src/main.py", 10) == (
        "https://github.com/org/repo/blob/abc123/src/main.py#L10"
    )
    assert provider.build_blob_url("org/repo", "abc123", "src/main.py") == (
        "https://github.com/org/repo/blob/abc123/src/main.py"
    )
    assert provider.build_blob_url("org/repo", "abc123", "  ") is None


def test_github_parse_webhook_ignored_event() -> None:
    provider = GitHubProvider(token="")
    body = b"{}"
    assert provider.parse_webhook({"X-GitHub-Event": "push"}, body) is None


@pytest.mark.asyncio
async def test_github_ensure_worktree() -> None:
    provider = GitHubProvider(token="tok")
    spec = WorkspaceSpec(
        review_id="r1",
        repo_full_name="org/repo",
        pr_number=1,
        head_sha="deadbeef0123456789deadbeef0123456789",
    )
    repo_base = Path("/workspaces/github/org__repo")
    expected = repo_base / "worktrees" / "pr-1-deadbee"
    prepared_workspace = PreparedWorkspace(
        repo_base=repo_base,
        mirror_path=repo_base / "mirror.git",
        worktree_path=expected,
        workspace=Workspace(path=expected, spec=spec),
    )

    with patch.object(
        provider._git_workspace,
        "prepare_workspace",
        new=AsyncMock(return_value=prepared_workspace),
    ) as mock_prepare:
        path = await provider.ensure_worktree(spec, repo_base)

    assert path == expected
    mock_prepare.assert_awaited_once()
    access = mock_prepare.await_args.args[2]
    assert access.clone_url == "https://x-access-token:tok@github.com/org/repo.git"


@pytest.mark.asyncio
async def test_github_prepare_review_prefers_local_diff() -> None:
    provider = GitHubProvider(token="tok")
    spec = WorkspaceSpec(
        review_id="r1",
        repo_full_name="org/repo",
        pr_number=1,
        head_sha="head-sha",
    )
    repo_base = Path("/workspaces/github/org__repo")
    prepared_workspace = PreparedWorkspace(
        repo_base=repo_base,
        mirror_path=repo_base / "mirror.git",
        worktree_path=repo_base / "worktrees" / "pr-1-headsha",
        workspace=Workspace(path=repo_base / "worktrees" / "pr-1-headsha", spec=spec),
    )

    with (
        patch.object(
            provider,
            "get_pr_metadata",
            new=AsyncMock(
                return_value=MagicMock(
                    repo_full_name="org/repo",
                    pr_number=1,
                    title="PR",
                    author="alice",
                    head_sha="head-sha",
                    base_sha="base-sha",
                    head_ref="feature",
                    base_ref="main",
                    html_url="https://example.com/pr/1",
                )
            ),
        ),
        patch.object(
            provider._git_workspace,
            "prepare_workspace",
            new=AsyncMock(return_value=prepared_workspace),
        ) as mock_prepare,
        patch.object(
            provider._git_workspace,
            "build_diff",
            new=AsyncMock(return_value="local diff"),
        ) as mock_diff,
    ):
        review = await provider.prepare_review(spec, repo_base)

    assert review.context.diff == "local diff"
    assert review.workspace == prepared_workspace
    mock_prepare.assert_awaited_once()
    mock_diff.assert_awaited_once()


@pytest.mark.asyncio
async def test_github_post_inline_comments() -> None:
    provider = GitHubProvider(token="tok")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        response = MagicMock()
        response.raise_for_status = MagicMock()
        response.json.return_value = {"id": 123}
        client.post.return_value = response
        client_cls.return_value = client

        diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -8,3 +8,4 @@
 context
 unchanged
+added line
"""
        result = await provider.post_inline_comments(
            "org/repo",
            1,
            "sha123",
            [InlineComment(path="a.py", line=10, body="issue")],
            diff=diff,
        )

        client.post.assert_awaited_once()
        call_kwargs = client.post.await_args.kwargs
        assert "comments" in client.post.await_args.args[0]
        assert call_kwargs["json"]["path"] == "a.py"
        assert isinstance(result, InlineCommentsResult)
        assert len(result.posted) == 1
        assert result.posted[0].remote_comment_id == "123"


@pytest.mark.asyncio
async def test_github_post_inline_comments_skips_lines_outside_diff() -> None:
    provider = GitHubProvider(token="tok")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        client_cls.return_value = client

        diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,1 +1,2 @@
 x
+y
"""
        result = await provider.post_inline_comments(
            "org/repo",
            1,
            "sha123",
            [InlineComment(path="a.py", line=99, body="not in diff")],
            diff=diff,
        )

        client.post.assert_not_awaited()
        assert result.posted == ()
        assert len(result.skipped) == 1


@pytest.mark.asyncio
async def test_github_post_inline_comments_422_skip() -> None:
    provider = GitHubProvider(token="tok")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        client_cls.return_value = client

        bad = httpx.Response(422, request=MagicMock(), text="not in hunk")
        good = MagicMock()
        good.raise_for_status = MagicMock()
        good.json.return_value = {"id": 456}

        client.post.side_effect = [
            httpx.HTTPStatusError("single bad", request=MagicMock(), response=bad),
            good,
        ]

        diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,1 +1,2 @@
 x
+y
"""
        comments = [
            InlineComment(path="a.py", line=2, body="bad"),
            InlineComment(path="a.py", line=1, body="ok"),
        ]
        result = await provider.post_inline_comments(
            "org/repo",
            1,
            "sha123",
            comments,
            diff=diff,
        )

        assert client.post.await_count == 2
        assert len(result.posted) == 1
        assert len(result.skipped) == 1


def test_parse_commentable_lines() -> None:
    diff = """diff --git a/src/foo.py b/src/foo.py
--- a/src/foo.py
+++ b/src/foo.py
@@ -10,4 +10,5 @@
 ctx
-old
+new
 tail
"""
    lines = parse_commentable_lines(diff)
    assert ("src/foo.py", 12, "RIGHT") in lines
    assert ("src/foo.py", 11, "LEFT") in lines


def test_filter_inline_comments() -> None:
    diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,1 +1,2 @@
 x
+y
"""
    comments = [
        InlineComment(path="a.py", line=2, body="ok"),
        InlineComment(path="a.py", line=50, body="skip"),
    ]
    valid, skipped = filter_inline_comments(comments, diff)
    assert len(valid) == 1
    assert valid[0].line == 2
    assert len(skipped) == 1


def test_build_opencode_config_includes_mcp() -> None:
    from app.providers.opencode_config import build_opencode_config_from_llm_providers

    config = build_opencode_config_from_llm_providers([], None, CodeReviewSettings())
    assert "mcp" in config
    assert config["mcp"]["coreview"]["type"] == "local"
    assert config["mcp"]["coreview"]["command"] == ["cogito-review-agent", "serve"]
    assert config["tools"] == {"question": False}
    assert config["permission"]["question"] == "deny"
    assert config["permission"]["doom_loop"] == "deny"
    assert config["permission"]["plan_enter"] == "deny"
    assert config["permission"]["plan_exit"] == "deny"
    assert config["permission"]["external_directory"] == "deny"
    assert config["permission"]["bash"] == {"*": "allow"}
    assert config["permission"]["task"] == "allow"
    agent = config["agent"]["code-reviewer"]
    assert agent["tools"]["coreview-git_fetch_pr_context"] is True
    assert agent["tools"]["coreview-ci_get_summary"] is True
    assert agent["tools"]["question"] is False
    assert agent["permission"]["bash"] == {"*": "allow"}
    assert agent["permission"]["task"] == "allow"
    assert agent["permission"]["todowrite"] == "allow"
    assert agent["permission"]["edit"] == "deny"
    assert agent["permission"]["question"] == "deny"
    assert agent["permission"]["doom_loop"] == "deny"
    assert agent["permission"]["plan_enter"] == "deny"
    assert agent["permission"]["plan_exit"] == "deny"


def test_build_opencode_config_uses_openai_compatible_provider() -> None:
    from datetime import UTC, datetime
    from uuid import uuid4

    from app.providers.opencode_config import build_opencode_config_from_llm_providers
    from app.repositories.llm_providers import LlmProviderRow
    from app.repositories.organizations import DEFAULT_ORG_ID

    now = datetime.now(UTC)
    llm = LlmProviderRow(
        id=uuid4(),
        organization_id=DEFAULT_ORG_ID,
        name="Default",
        provider_id="openai-compat",
        base_url="https://llm.example.com/v1",
        api_token="secret",
        model="my-model",
        opencode_model="",
        is_default=True,
        enabled=True,
        created_at=now,
        updated_at=now,
    )
    config = build_opencode_config_from_llm_providers([llm], llm)
    provider = config["provider"]["openai-compat"]
    assert provider["npm"] == "@ai-sdk/openai-compatible"
    assert provider["options"]["baseURL"] == "https://llm.example.com/v1"
    assert provider["options"]["apiKey"] == "secret"
    assert "my-model" in provider["models"]
    assert config["agent"]["code-reviewer"]["model"] == "openai-compat/my-model"


def test_provider_factory_github_docker() -> None:
    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="github",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
    )
    providers = build_providers(
        runtime,
        infra=CodeReviewSettings(runtime_provider="docker"),
        org_settings=sample_org_settings(),
    )
    assert providers.git is not None
    assert providers.runtime is not None
    assert providers.runtime.__class__.__name__ == "DockerRuntimeProvider"


def test_provider_factory_azure_devops() -> None:
    from coreview_shared.ci.noop import NoOpCIProvider
    from coreview_shared.git.azure_devops import AzureDevOpsProvider

    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="azure-devops",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
        ado_organization="fabrikam",
        ado_project="MyProject",
        ado_pat="pat",
    )
    providers = build_providers(runtime, org_settings=sample_org_settings())
    assert isinstance(providers.git, AzureDevOpsProvider)
    assert isinstance(providers.ci, NoOpCIProvider)


def test_provider_factory_gitlab() -> None:
    from coreview_shared.ci.gitlab import GitLabCIProvider
    from coreview_shared.git.gitlab import GitLabProvider

    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="gitlab",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
        gitlab_base_url="https://gitlab.example.com",
        gitlab_token="glpat-test",
        gitlab_webhook_secret="secret",
        bitbucket_token="",
        bitbucket_webhook_secret="",
        bitbucket_dc_base_url="",
        bitbucket_dc_token="",
        bitbucket_dc_webhook_username="",
        bitbucket_dc_webhook_password="",
    )
    providers = build_providers(runtime, org_settings=sample_org_settings())
    assert isinstance(providers.git, GitLabProvider)
    assert isinstance(providers.ci, GitLabCIProvider)


def test_provider_factory_bitbucket_cloud() -> None:
    from coreview_shared.ci.bitbucket_cloud import BitbucketCloudCIProvider
    from coreview_shared.git.bitbucket_cloud import BitbucketCloudProvider

    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="bitbucket",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
        bitbucket_token="bb-token",
        bitbucket_webhook_secret="hook-secret",
    )
    providers = build_providers(runtime, org_settings=sample_org_settings())
    assert isinstance(providers.git, BitbucketCloudProvider)
    assert isinstance(providers.ci, BitbucketCloudCIProvider)


def test_provider_factory_bitbucket_dc() -> None:
    from coreview_shared.ci.bitbucket_dc import BitbucketDataCenterCIProvider
    from coreview_shared.git.bitbucket_dc import BitbucketDataCenterProvider

    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="bitbucket-dc",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
        bitbucket_dc_base_url="https://bitbucket.example.com",
        bitbucket_dc_token="dc-token",
    )
    providers = build_providers(runtime, org_settings=sample_org_settings())
    assert isinstance(providers.git, BitbucketDataCenterProvider)
    assert isinstance(providers.ci, BitbucketDataCenterCIProvider)


def test_provider_factory_unsupported_git() -> None:
    from app.providers.factory import build_providers

    runtime = ReviewRuntimeConfig(
        git_provider="unknown-provider",
        github_webhook_secret="",
        github_token="",
        llm_provider_id="openai-compat",
        llm_base_url="https://api.openai.com/v1",
        llm_api_token="",
        llm_model="gpt-4o",
    )
    with pytest.raises(NotImplementedError):
        build_providers(runtime, org_settings=sample_org_settings())


def test_docker_client_uses_explicit_host() -> None:
    from coreview_shared.runtime.docker import client as docker_client

    docker_client.reset_docker_client()
    mock_client = MagicMock()
    mock_client.ping = MagicMock()

    with patch.object(
        docker_client.docker, "DockerClient", return_value=mock_client
    ) as ctor:
        client = docker_client.get_docker_client("unix:///custom.sock")

    assert client is mock_client
    ctor.assert_called_once_with(base_url="unix:///custom.sock")
    docker_client.reset_docker_client()


@pytest.mark.asyncio
async def test_gitlab_post_inline_comments_returns_artifacts() -> None:
    from coreview_shared.git.gitlab import GitLabProvider

    provider = GitLabProvider(token="tok", base_url="https://gitlab.example.com")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        mr_response = MagicMock()
        mr_response.raise_for_status = MagicMock()
        mr_response.json.return_value = {
            "diff_refs": {
                "base_sha": "base",
                "head_sha": "head",
                "start_sha": "start",
            }
        }
        discussion_response = MagicMock()
        discussion_response.raise_for_status = MagicMock()
        discussion_response.json.return_value = {
            "id": "disc-1",
            "notes": [{"id": 501}],
        }
        client.get.return_value = mr_response
        client.post.return_value = discussion_response
        client_cls.return_value = client

        diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,1 +1,2 @@
 x
+y
"""
        result = await provider.post_inline_comments(
            "acme/backend",
            1,
            "head",
            [InlineComment(path="a.py", line=2, body="issue")],
            diff=diff,
        )

        assert len(result.posted) == 1
        assert result.posted[0].remote_comment_id == "501"
        assert result.posted[0].remote_thread_id == "disc-1"


@pytest.mark.asyncio
async def test_bitbucket_cloud_post_review_comment_returns_artifact() -> None:
    from coreview_shared.git.bitbucket_cloud import BitbucketCloudProvider

    provider = BitbucketCloudProvider(token="tok")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        response = MagicMock()
        response.raise_for_status = MagicMock()
        response.json.return_value = {"id": 77}
        client.post.return_value = response
        client_cls.return_value = client

        artifact = await provider.post_review_comment("acme/backend", 1, "summary")
        assert artifact is not None
        assert artifact.remote_comment_id == "77"


@pytest.mark.asyncio
async def test_azure_devops_post_review_comment_returns_artifact() -> None:
    from coreview_shared.git.azure_devops import AzureDevOpsProvider

    provider = AzureDevOpsProvider(pat="pat", organization="fab", project="proj")
    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        repo_response = MagicMock()
        repo_response.raise_for_status = MagicMock()
        repo_response.json.return_value = {"id": "repo-guid"}
        thread_response = MagicMock()
        thread_response.raise_for_status = MagicMock()
        thread_response.json.return_value = {
            "id": 9,
            "comments": [{"id": 42}],
        }
        client.get.return_value = repo_response
        client.post.return_value = thread_response
        client_cls.return_value = client

        artifact = await provider.post_review_comment("fab/proj/repo", 1, "summary")
        assert artifact is not None
        assert artifact.remote_comment_id == "42"
        assert artifact.remote_thread_id == "9"


def test_handled_webhook_actions() -> None:
    assert "opened" in HANDLED_WEBHOOK_ACTIONS
    assert "closed" not in HANDLED_WEBHOOK_ACTIONS
