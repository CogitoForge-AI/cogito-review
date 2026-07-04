from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal

import httpx

from coreview_shared.git.comment_reply import ThreadMessage
from coreview_shared.git.models import ReviewCommentArtifact

logger = logging.getLogger(__name__)


class GitHubCommentReplyPublisher:
    API_BASE = "https://api.github.com"

    def __init__(self, token: str) -> None:
        self._token = token

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def post_inline_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                (
                    f"{self.API_BASE}/repos/{repo_full_name}/pulls/"
                    f"{pr_number}/comments/{thread_root_comment_id}/replies"
                ),
                headers=self._headers(),
                json={"body": body},
            )
            response.raise_for_status()
            data = response.json()
        comment_id = data.get("id")
        if comment_id is None:
            msg = "GitHub inline reply missing comment id"
            raise RuntimeError(msg)
        return ReviewCommentArtifact(
            comment_kind="inline",
            remote_comment_id=str(comment_id),
            body=body,
        )

    async def post_summary_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact:
        del thread_root_comment_id
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.API_BASE}/repos/{repo_full_name}/issues/{pr_number}/comments",
                headers=self._headers(),
                json={"body": body},
            )
            response.raise_for_status()
            data = response.json()
        comment_id = data.get("id")
        if comment_id is None:
            msg = "GitHub summary reply missing comment id"
            raise RuntimeError(msg)
        return ReviewCommentArtifact(
            comment_kind="summary",
            remote_comment_id=str(comment_id),
            body=body,
        )

    async def fetch_thread_messages(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        comment_kind: Literal["inline", "summary"],
        limit: int = 20,
    ) -> tuple[ThreadMessage, ...]:
        if comment_kind == "summary":
            return await self._fetch_issue_comments(
                repo_full_name,
                pr_number,
                thread_root_comment_id,
                limit,
            )
        return await self._fetch_inline_thread(
            repo_full_name,
            pr_number,
            thread_root_comment_id,
            limit,
        )

    async def _fetch_inline_thread(
        self,
        repo_full_name: str,
        pr_number: int,
        thread_root_comment_id: str,
        limit: int,
    ) -> tuple[ThreadMessage, ...]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.API_BASE}/repos/{repo_full_name}/pulls/{pr_number}/comments",
                headers=self._headers(),
                params={"per_page": min(limit, 100)},
            )
            response.raise_for_status()
            comments = response.json()
        if not isinstance(comments, list):
            return ()
        root_id = int(thread_root_comment_id)
        thread_ids = {root_id}
        changed = True
        while changed:
            changed = False
            for item in comments:
                if not isinstance(item, dict):
                    continue
                comment_id = item.get("id")
                in_reply_to = item.get("in_reply_to_id")
                if comment_id is None:
                    continue
                if in_reply_to in thread_ids and int(comment_id) not in thread_ids:
                    thread_ids.add(int(comment_id))
                    changed = True
        messages: list[ThreadMessage] = []
        for item in comments:
            if not isinstance(item, dict):
                continue
            comment_id = item.get("id")
            if comment_id is None or int(comment_id) not in thread_ids:
                continue
            user = item.get("user") if isinstance(item.get("user"), dict) else {}
            messages.append(
                ThreadMessage(
                    remote_comment_id=str(comment_id),
                    actor_login=str(user.get("login") or ""),
                    body=str(item.get("body") or ""),
                    created_at=_parse_github_timestamp(
                        str(item.get("created_at") or "")
                    ),
                    actor_type=str(user.get("type") or "unknown").lower(),
                )
            )
        messages.sort(
            key=lambda message: message.created_at or datetime.min.replace(tzinfo=UTC)
        )
        return tuple(messages[:limit])

    async def _fetch_issue_comments(
        self,
        repo_full_name: str,
        pr_number: int,
        thread_root_comment_id: str,
        limit: int,
    ) -> tuple[ThreadMessage, ...]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.API_BASE}/repos/{repo_full_name}/issues/{pr_number}/comments",
                headers=self._headers(),
                params={"per_page": min(limit, 100)},
            )
            response.raise_for_status()
            comments = response.json()
        if not isinstance(comments, list):
            return ()
        root_id = str(thread_root_comment_id)
        messages: list[ThreadMessage] = []
        for item in comments:
            if not isinstance(item, dict):
                continue
            comment_id = item.get("id")
            if comment_id is None:
                continue
            in_reply_to = item.get("in_reply_to_id")
            is_root = str(comment_id) == root_id
            is_reply = in_reply_to is not None and str(in_reply_to) == root_id
            if not is_root and not is_reply:
                continue
            user = item.get("user") if isinstance(item.get("user"), dict) else {}
            messages.append(
                ThreadMessage(
                    remote_comment_id=str(comment_id),
                    actor_login=str(user.get("login") or ""),
                    body=str(item.get("body") or ""),
                    created_at=_parse_github_timestamp(
                        str(item.get("created_at") or "")
                    ),
                    actor_type=str(user.get("type") or "unknown").lower(),
                )
            )
        messages.sort(
            key=lambda message: message.created_at or datetime.min.replace(tzinfo=UTC)
        )
        return tuple(messages[:limit])


def _parse_github_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        logger.warning("Invalid GitHub timestamp: %s", value)
        return None
