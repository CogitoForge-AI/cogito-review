from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from coreview_shared.schemas.review_callback import (
    ReviewCallbackAgent,
    ReviewCallbackEvent,
    ReviewCallbackRequest,
)

from app.services.review_callback_handler import handle_review_callback


@pytest.mark.asyncio
async def test_followup_completed_updates_response_comment_id() -> None:
    from datetime import UTC, datetime
    from uuid import uuid4

    review_id = uuid4()
    event = ReviewCallbackEvent(
        event="review.completed",
        review_id=str(review_id),
        occurred_at=datetime.now(tz=UTC),
        agent=ReviewCallbackAgent(name="cogito-review-agent", version="test"),
        request=ReviewCallbackRequest(
            git_provider="github",
            repo_full_name="acme/app",
            pr_number=1,
            head_sha="abc",
        ),
        metadata={
            "review_type": "followup",
            "response_remote_comment_id": "555",
            "response_body": "Here is the fix.",
        },
    )
    conn = AsyncMock()
    review_row = MagicMock()
    review_row.review_type = "followup"
    review_row.repo_integration_id = None

    with patch("app.services.review_callback_handler.ReviewRepository") as repo_cls:
        repo = repo_cls.return_value
        repo.get = AsyncMock(side_effect=[review_row, review_row])
        repo.update_followup_response = AsyncMock()
        repo.update_status = AsyncMock()
        with patch(
            "app.services.review_callback_handler.persist_token_usage_from_callback",
            new=AsyncMock(),
        ):
            await handle_review_callback(conn, event)

    repo.update_followup_response.assert_awaited_once_with(
        review_id,
        response_remote_comment_id="555",
        response_body="Here is the fix.",
    )
    repo.update_status.assert_awaited_once()
