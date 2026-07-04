from __future__ import annotations

from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.repositories.repo_integrations import RepoIntegrationRow
from app.repositories.review_analytics import ReviewAnalyticsRepository
from app.services.comment_events.base import HandlerResult
from app.services.review_analytics_events import (
    _record_human_reply,
    supports_applied_fixed_metric,
)


class AnalyticsCommentHandler:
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
        from datetime import UTC, datetime

        event_at = parsed.trigger_created_at
        if event_at is None:
            event_at = datetime.now(tz=UTC)
        await _record_human_reply(
            conn,
            provider=parsed.provider,
            repo_integration=repo_integration,
            repo_full_name=parsed.repo_full_name,
            pr_number=parsed.pr_number,
            artifact=artifact,
            event_at=event_at,
            actor_login=parsed.actor_login,
            body=parsed.trigger_body,
            provider_delivery_id=parsed.delivery_id,
            provider_event_id="created",
            provider_object_id=parsed.trigger_remote_comment_id,
            payload={},
            dedup_prefix=f"{parsed.provider}:{parsed.delivery_id}",
            include_resolution_feedback=supports_applied_fixed_metric(parsed.provider),
        )
        return HandlerResult(detail="analytics recorded")


async def resolve_comment_artifact(
    conn,
    *,
    parsed: ParsedCommentEvent,
) -> object | None:
    repo = ReviewAnalyticsRepository(conn)
    if parsed.comment_kind == "summary":
        artifact = await repo.get_comment_artifact_by_remote_comment(
            provider=parsed.provider,
            repo_full_name=parsed.repo_full_name,
            pr_number=parsed.pr_number,
            remote_comment_id=parsed.parent_remote_comment_id,
        )
        if artifact is not None:
            return artifact
    return await repo.get_comment_artifact_by_remote_comment(
        provider=parsed.provider,
        repo_full_name=parsed.repo_full_name,
        pr_number=parsed.pr_number,
        remote_comment_id=parsed.parent_remote_comment_id,
    )
