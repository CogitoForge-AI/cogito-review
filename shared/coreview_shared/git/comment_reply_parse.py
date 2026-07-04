from __future__ import annotations

import json
from typing import Protocol

from coreview_shared.git.comment_events import ParsedCommentEvent
from coreview_shared.git.github_comment_reply import _parse_github_timestamp


class CommentReplyParser(Protocol):
    def parse_comment_event(
        self,
        headers: dict[str, str],
        body: bytes,
    ) -> ParsedCommentEvent | None: ...


def _normalized_headers(headers: dict[str, str]) -> dict[str, str]:
    return {key.lower(): value for key, value in headers.items()}


def _github_actor_type(sender: object) -> str:
    if not isinstance(sender, dict):
        return "unknown"
    actor_type = str(sender.get("type") or "").lower()
    if actor_type == "user":
        return "human"
    return "bot"


def _github_actor_login(sender: object) -> str:
    if isinstance(sender, dict):
        return str(sender.get("login") or "")
    return ""


class GitHubCommentReplyParser:
    def parse_comment_event(
        self,
        headers: dict[str, str],
        body: bytes,
    ) -> ParsedCommentEvent | None:
        normalized = _normalized_headers(headers)
        event_type = normalized.get("x-github-event", "")
        delivery_id = normalized.get("x-github-delivery", "")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return None
        if event_type == "pull_request_review_comment":
            return self._parse_review_comment(payload, delivery_id)
        if event_type == "issue_comment":
            return self._parse_issue_comment(payload, delivery_id)
        return None

    def _parse_review_comment(
        self,
        payload: dict,
        delivery_id: str,
    ) -> ParsedCommentEvent | None:
        if str(payload.get("action") or "") != "created":
            return None
        comment = payload.get("comment")
        pull_request = payload.get("pull_request")
        repository = payload.get("repository")
        sender = payload.get("sender")
        if not isinstance(comment, dict) or not isinstance(pull_request, dict):
            return None
        if _github_actor_type(sender) != "human":
            return None
        parent_id = comment.get("in_reply_to_id")
        if parent_id is None:
            return None
        repo_full_name = ""
        if isinstance(repository, dict):
            repo_full_name = str(repository.get("full_name") or "")
        pr_number = int(pull_request.get("number") or 0)
        if not repo_full_name or pr_number < 1:
            return None
        head_sha = None
        head = pull_request.get("head")
        if isinstance(head, dict):
            head_sha = str(head.get("sha") or "") or None
        return ParsedCommentEvent(
            provider="github",
            repo_full_name=repo_full_name,
            pr_number=pr_number,
            parent_remote_comment_id=str(parent_id),
            trigger_remote_comment_id=str(comment.get("id") or ""),
            trigger_body=str(comment.get("body") or ""),
            actor_login=_github_actor_login(sender),
            actor_type="human",
            delivery_id=delivery_id,
            comment_kind="inline",
            head_sha=head_sha,
            trigger_created_at=_parse_github_timestamp(
                str(comment.get("created_at") or "")
            ),
        )

    def _parse_issue_comment(
        self,
        payload: dict,
        delivery_id: str,
    ) -> ParsedCommentEvent | None:
        if str(payload.get("action") or "") != "created":
            return None
        comment = payload.get("comment")
        issue = payload.get("issue")
        repository = payload.get("repository")
        sender = payload.get("sender")
        if not isinstance(comment, dict) or not isinstance(issue, dict):
            return None
        if _github_actor_type(sender) != "human":
            return None
        parent_id = comment.get("in_reply_to_id")
        if parent_id is None:
            return None
        repo_full_name = ""
        if isinstance(repository, dict):
            repo_full_name = str(repository.get("full_name") or "")
        pr_number = int(issue.get("number") or 0)
        if not repo_full_name or pr_number < 1:
            return None
        return ParsedCommentEvent(
            provider="github",
            repo_full_name=repo_full_name,
            pr_number=pr_number,
            parent_remote_comment_id=str(parent_id),
            trigger_remote_comment_id=str(comment.get("id") or ""),
            trigger_body=str(comment.get("body") or ""),
            actor_login=_github_actor_login(sender),
            actor_type="human",
            delivery_id=delivery_id,
            comment_kind="summary",
            head_sha=None,
            trigger_created_at=_parse_github_timestamp(
                str(comment.get("created_at") or "")
            ),
        )


class UnsupportedCommentReplyParser:
    def __init__(self, provider: str) -> None:
        self._provider = provider

    def parse_comment_event(
        self,
        headers: dict[str, str],
        body: bytes,
    ) -> ParsedCommentEvent | None:
        del headers, body
        return None
