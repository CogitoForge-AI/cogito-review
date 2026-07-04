from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID


class CommentEventKind(StrEnum):
    IGNORED = "ignored"
    ANALYTICS_FEEDBACK = "analytics_feedback"
    AGENT_FOLLOWUP = "agent_followup"


@dataclass(frozen=True, slots=True)
class ParsedCommentEvent:
    provider: str
    repo_full_name: str
    pr_number: int
    parent_remote_comment_id: str
    trigger_remote_comment_id: str
    trigger_body: str
    actor_login: str
    actor_type: str
    delivery_id: str
    comment_kind: Literal["inline", "summary"]
    head_sha: str | None = None
    trigger_created_at: datetime | None = None
    comment_artifact_id: UUID | None = None
    parent_review_id: UUID | None = None
    review_finding_id: UUID | None = None
