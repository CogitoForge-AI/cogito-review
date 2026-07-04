from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.repositories.repo_integrations import RepoIntegrationRow
from app.repositories.review_analytics import ReviewCommentArtifactRow


@dataclass(frozen=True, slots=True)
class HandlerResult:
    handled: bool = True
    detail: str = ""


class CommentEventHandler(Protocol):
    async def handle(
        self,
        conn,
        *,
        parsed: ParsedCommentEvent,
        artifact: ReviewCommentArtifactRow,
        repo_integration: RepoIntegrationRow,
        kind: CommentEventKind,
    ) -> HandlerResult: ...
