from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from coreview_shared.git.comment_reply_parse import GitHubCommentReplyParser


def _headers(event_type: str) -> dict[str, str]:
    return {
        "X-GitHub-Event": event_type,
        "X-GitHub-Delivery": "delivery-1",
    }


def test_github_parser_review_comment_reply() -> None:
    payload = {
        "action": "created",
        "repository": {"full_name": "acme/app"},
        "pull_request": {"number": 7, "head": {"sha": "abc123"}},
        "comment": {
            "id": 999,
            "in_reply_to_id": 111,
            "body": "Can you explain more?",
        },
        "sender": {"login": "dev", "type": "User"},
    }
    parser = GitHubCommentReplyParser()
    event = parser.parse_comment_event(
        _headers("pull_request_review_comment"),
        json.dumps(payload).encode(),
    )
    assert event is not None
    assert event.provider == "github"
    assert event.repo_full_name == "acme/app"
    assert event.pr_number == 7
    assert event.parent_remote_comment_id == "111"
    assert event.trigger_remote_comment_id == "999"
    assert event.comment_kind == "inline"
    assert event.actor_type == "human"


def test_github_parser_ignores_non_reply() -> None:
    payload = {
        "action": "created",
        "repository": {"full_name": "acme/app"},
        "pull_request": {"number": 7},
        "comment": {"id": 999, "body": "top-level"},
        "sender": {"login": "dev", "type": "User"},
    }
    parser = GitHubCommentReplyParser()
    event = parser.parse_comment_event(
        _headers("pull_request_review_comment"),
        json.dumps(payload).encode(),
    )
    assert event is None


def test_github_parser_issue_comment_reply() -> None:
    payload = {
        "action": "created",
        "repository": {"full_name": "acme/app"},
        "issue": {"number": 7},
        "comment": {
            "id": 888,
            "in_reply_to_id": 222,
            "body": "Question about summary",
        },
        "sender": {"login": "dev", "type": "User"},
    }
    parser = GitHubCommentReplyParser()
    event = parser.parse_comment_event(
        _headers("issue_comment"),
        json.dumps(payload).encode(),
    )
    assert event is not None
    assert event.comment_kind == "summary"
    assert event.parent_remote_comment_id == "222"


@pytest.mark.asyncio
async def test_github_publisher_inline_reply() -> None:
    from coreview_shared.git.github_comment_reply import GitHubCommentReplyPublisher

    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json.return_value = {"id": 42}
    mock_http = AsyncMock()
    mock_http.post.return_value = response
    mock_http.__aenter__.return_value = mock_http
    mock_http.__aexit__.return_value = None

    with patch(
        "coreview_shared.git.github_comment_reply.httpx.AsyncClient",
        return_value=mock_http,
    ):
        publisher = GitHubCommentReplyPublisher(token="token")
        artifact = await publisher.post_inline_thread_reply(
            "acme/app",
            7,
            thread_root_comment_id="111",
            body="Here is more detail.",
        )

    assert artifact.remote_comment_id == "42"
    assert artifact.comment_kind == "inline"
    url = mock_http.post.await_args.args[0]
    assert "/pulls/7/comments/111/replies" in url
