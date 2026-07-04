from __future__ import annotations

from coreview_shared.git.comment_events import CommentEventKind

from app.services.comment_events.analytics_handler import AnalyticsCommentHandler
from app.services.comment_events.base import CommentEventHandler
from app.services.comment_events.followup_handler import FollowupCommentHandler

_HANDLERS: dict[CommentEventKind, list[CommentEventHandler]] = {
    CommentEventKind.ANALYTICS_FEEDBACK: [AnalyticsCommentHandler()],
    CommentEventKind.AGENT_FOLLOWUP: [
        AnalyticsCommentHandler(),
        FollowupCommentHandler(),
    ],
}


def get_handlers(kind: CommentEventKind) -> list[CommentEventHandler]:
    return list(_HANDLERS.get(kind, ()))
