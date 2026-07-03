from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.repositories.review_analytics import ReviewAnalyticsRepository


@pytest.mark.asyncio
async def test_map_latest_quality_feedback_by_finding_returns_empty_map() -> None:
    review_id = uuid4()
    conn = AsyncMock()
    conn.fetch = AsyncMock(return_value=[])

    repo = ReviewAnalyticsRepository(conn)
    result = await repo.map_latest_quality_feedback_by_finding(review_id)

    assert result == {}
    conn.fetch.assert_awaited_once()
    assert conn.fetch.await_args.args[1] == review_id


@pytest.mark.asyncio
async def test_map_latest_quality_feedback_by_finding_parses_latest_values() -> None:
    finding_helpful = uuid4()
    finding_not_helpful = uuid4()
    conn = AsyncMock()
    conn.fetch = AsyncMock(
        return_value=[
            {
                "review_finding_id": finding_helpful,
                "feedback_value": "helpful",
            },
            {
                "review_finding_id": finding_not_helpful,
                "feedback_value": "not_helpful",
            },
        ]
    )

    repo = ReviewAnalyticsRepository(conn)
    result = await repo.map_latest_quality_feedback_by_finding(uuid4())

    assert result == {
        finding_helpful: "helpful",
        finding_not_helpful: "not_helpful",
    }


@pytest.mark.asyncio
async def test_map_latest_quality_feedback_by_finding_skips_unknown_values() -> None:
    finding_id = uuid4()
    conn = AsyncMock()
    conn.fetch = AsyncMock(
        return_value=[
            {
                "review_finding_id": finding_id,
                "feedback_value": "unexpected",
            },
        ]
    )

    repo = ReviewAnalyticsRepository(conn)
    result = await repo.map_latest_quality_feedback_by_finding(uuid4())

    assert result == {}
