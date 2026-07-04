from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from coreview_shared.git.models import ReviewCommentArtifact


@dataclass(frozen=True, slots=True)
class ThreadMessage:
    remote_comment_id: str
    actor_login: str
    body: str
    created_at: datetime | None = None
    actor_type: str = "unknown"


class CommentReplyPublisher(Protocol):
    async def post_inline_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact: ...

    async def post_summary_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact: ...

    async def fetch_thread_messages(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        comment_kind: Literal["inline", "summary"],
        limit: int = 20,
    ) -> tuple[ThreadMessage, ...]: ...


class UnsupportedCommentReplyPublisher:
    def __init__(self, provider: str) -> None:
        self._provider = provider

    def _raise(self) -> None:
        msg = f"Comment reply not implemented for provider: {self._provider}"
        raise NotImplementedError(msg)

    async def post_inline_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact:
        del repo_full_name, pr_number, thread_root_comment_id, body
        self._raise()

    async def post_summary_thread_reply(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        body: str,
    ) -> ReviewCommentArtifact:
        del repo_full_name, pr_number, thread_root_comment_id, body
        self._raise()

    async def fetch_thread_messages(
        self,
        repo_full_name: str,
        pr_number: int,
        *,
        thread_root_comment_id: str,
        comment_kind: Literal["inline", "summary"],
        limit: int = 20,
    ) -> tuple[ThreadMessage, ...]:
        del (
            repo_full_name,
            pr_number,
            thread_root_comment_id,
            comment_kind,
            limit,
        )
        self._raise()
