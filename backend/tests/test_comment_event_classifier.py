from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.services.comment_events.classifier import classify_event


def _event(body: str, *, artifact_id=...):
    from uuid import uuid4

    resolved_artifact_id = uuid4() if artifact_id is ... else artifact_id
    return ParsedCommentEvent(
        provider="github",
        repo_full_name="acme/app",
        pr_number=1,
        parent_remote_comment_id="111",
        trigger_remote_comment_id="999",
        trigger_body=body,
        actor_login="dev",
        actor_type="human",
        delivery_id="delivery-1",
        comment_kind="inline",
        comment_artifact_id=resolved_artifact_id,
        parent_review_id=uuid4(),
    )


def test_classify_feedback_keyword() -> None:
    event = _event("Helpful")
    assert classify_event(event) is CommentEventKind.ANALYTICS_FEEDBACK


def test_classify_agent_followup() -> None:
    event = _event("Can you explain why this is an issue?")
    assert classify_event(event) is CommentEventKind.AGENT_FOLLOWUP


def test_classify_ignored_without_artifact() -> None:
    event = _event("question", artifact_id=None)
    assert classify_event(event) is CommentEventKind.IGNORED
