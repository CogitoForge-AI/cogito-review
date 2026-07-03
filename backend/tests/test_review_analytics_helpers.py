from app.services.review_analytics_metrics import (
    gap_reason_for_metric,
    is_low_sample,
)


def test_gap_reason_for_merge_metrics() -> None:
    assert gap_reason_for_metric("pr_time_to_merge", 0) == "no_merges"
    assert gap_reason_for_metric("review_ready_to_merge", 0) == "no_merges"
    assert gap_reason_for_metric("helpful_rate", 0) == "no_data"
    assert gap_reason_for_metric("helpful_rate", 3) is None


def test_is_low_sample_threshold() -> None:
    assert is_low_sample(0, threshold=5) is False
    assert is_low_sample(1, threshold=5) is True
    assert is_low_sample(5, threshold=5) is False
