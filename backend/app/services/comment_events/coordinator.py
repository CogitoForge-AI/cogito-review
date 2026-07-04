from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent
from coreview_shared.git.comment_reply_factory import get_comment_reply_parser

from app.repositories.repo_integrations import RepoIntegrationRow
from app.services.comment_events.analytics_handler import resolve_comment_artifact
from app.services.comment_events.classifier import classify_event
from app.services.comment_events.registry import get_handlers


@dataclass(frozen=True, slots=True)
class CoordinatorResult:
    kind: CommentEventKind
    detail: str = ""
    followup_review_id: UUID | None = None


async def handle_webhook_comment(
    conn,
    *,
    repo_integration: RepoIntegrationRow,
    body: bytes,
    headers: dict[str, str],
) -> CoordinatorResult:
    parser = get_comment_reply_parser(repo_integration.git_provider)
    parsed = parser.parse_comment_event(headers, body)
    if parsed is None:
        return CoordinatorResult(
            kind=CommentEventKind.IGNORED,
            detail="not a comment reply",
        )
    artifact = await resolve_comment_artifact(conn, parsed=parsed)
    if artifact is None:
        return CoordinatorResult(
            kind=CommentEventKind.IGNORED,
            detail="no matching AI comment",
        )
    parsed = _attach_artifact_metadata(parsed, artifact)
    kind = classify_event(parsed)
    if kind is CommentEventKind.IGNORED:
        return CoordinatorResult(kind=kind, detail="ignored")
    followup_review_id: UUID | None = None
    detail = ""
    for handler in get_handlers(kind):
        result = await handler.handle(
            conn,
            parsed=parsed,
            artifact=artifact,
            repo_integration=repo_integration,
            kind=kind,
        )
        if result.detail:
            detail = result.detail
    if kind is CommentEventKind.AGENT_FOLLOWUP:
        from app.repositories.reviews import ReviewRepository

        existing = await ReviewRepository(conn).get_by_trigger_comment_id(
            parsed.trigger_remote_comment_id
        )
        if existing is not None:
            followup_review_id = existing.id
    return CoordinatorResult(
        kind=kind,
        detail=detail or kind.value,
        followup_review_id=followup_review_id,
    )


def _attach_artifact_metadata(
    parsed: ParsedCommentEvent,
    artifact,
) -> ParsedCommentEvent:
    return ParsedCommentEvent(
        provider=parsed.provider,
        repo_full_name=parsed.repo_full_name,
        pr_number=parsed.pr_number,
        parent_remote_comment_id=artifact.remote_comment_id,
        trigger_remote_comment_id=parsed.trigger_remote_comment_id,
        trigger_body=parsed.trigger_body,
        actor_login=parsed.actor_login,
        actor_type=parsed.actor_type,
        delivery_id=parsed.delivery_id,
        comment_kind=artifact.comment_kind,  # type: ignore[arg-type]
        head_sha=parsed.head_sha,
        comment_artifact_id=artifact.id,
        parent_review_id=artifact.review_id,
        review_finding_id=artifact.review_finding_id,
    )
