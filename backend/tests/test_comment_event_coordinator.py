from coreview_shared.git.comment_events import CommentEventKind, ParsedCommentEvent

from app.services.comment_events.classifier import classify_event


def test_github_parser_and_classifier_integration() -> None:
    import json

    from coreview_shared.git.comment_reply_parse import GitHubCommentReplyParser

    payload = {
        "action": "created",
        "repository": {"full_name": "acme/app"},
        "pull_request": {"number": 7},
        "comment": {
            "id": 999,
            "in_reply_to_id": 111,
            "body": "Why is this flagged?",
            "created_at": "2026-07-04T00:00:00Z",
        },
        "sender": {"login": "dev", "type": "User"},
    }
    parsed = GitHubCommentReplyParser().parse_comment_event(
        {
            "X-GitHub-Event": "pull_request_review_comment",
            "X-GitHub-Delivery": "delivery-1",
        },
        json.dumps(payload).encode(),
    )
    assert parsed is not None
    assert parsed.parent_remote_comment_id == "111"
    without_artifact = ParsedCommentEvent(
        provider=parsed.provider,
        repo_full_name=parsed.repo_full_name,
        pr_number=parsed.pr_number,
        parent_remote_comment_id=parsed.parent_remote_comment_id,
        trigger_remote_comment_id=parsed.trigger_remote_comment_id,
        trigger_body=parsed.trigger_body,
        actor_login=parsed.actor_login,
        actor_type=parsed.actor_type,
        delivery_id=parsed.delivery_id,
        comment_kind=parsed.comment_kind,
    )
    assert classify_event(without_artifact) is CommentEventKind.IGNORED
