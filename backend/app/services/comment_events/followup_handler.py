"""Enqueue agent follow-up when a human replies to a Cogito Review comment.

Rate limiting is intentionally deferred. Future work: cap replies per thread
and per PR (for example 3 per thread / 24h and 10 per PR / day).
"""

from __future__ import annotations

import logging

from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.jobs.review import run_review
from app.repositories.repo_integrations import RepoIntegrationRow
from app.repositories.reviews import ReviewRepository
from app.services.comment_events.base import HandlerResult

logger = logging.getLogger(__name__)

_FOLLOWUP_PROVIDERS = frozenset({"github"})


class FollowupCommentHandler:
    async def handle(
        self,
        conn,
        *,
        parsed: ParsedCommentEvent,
        artifact,
        repo_integration: RepoIntegrationRow,
        kind: CommentEventKind,
    ) -> HandlerResult:
        del kind
        if parsed.provider not in _FOLLOWUP_PROVIDERS:
            return HandlerResult(
                handled=False,
                detail=f"followup not supported for provider: {parsed.provider}",
            )
        review_repo = ReviewRepository(conn)
        existing = await review_repo.get_by_trigger_comment_id(
            parsed.trigger_remote_comment_id
        )
        if existing is not None:
            return HandlerResult(detail="followup already enqueued")
        followup = await review_repo.create_followup(
            artifact=artifact,
            parsed=parsed,
            delivery_id=parsed.delivery_id or None,
        )
        run_review.delay(str(followup.id))
        logger.info(
            "Enqueued follow-up review %s for artifact %s",
            followup.id,
            artifact.id,
        )
        return HandlerResult(detail="followup enqueued")
