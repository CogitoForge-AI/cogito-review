from __future__ import annotations

from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.services.review_analytics_events import (
    normalize_feedback_keyword,
    normalize_resolution_feedback_keyword,
)


def classify_event(parsed: ParsedCommentEvent) -> CommentEventKind:
    if parsed.comment_artifact_id is None:
        return CommentEventKind.IGNORED
    if parsed.actor_type != "human":
        return CommentEventKind.IGNORED
    if normalize_feedback_keyword(parsed.trigger_body) is not None:
        return CommentEventKind.ANALYTICS_FEEDBACK
    if normalize_resolution_feedback_keyword(parsed.trigger_body) is not None:
        return CommentEventKind.ANALYTICS_FEEDBACK
    return CommentEventKind.AGENT_FOLLOWUP
