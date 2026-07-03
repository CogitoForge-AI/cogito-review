from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from statistics import median
from uuid import UUID, uuid4

from app.config import get_code_review_settings
from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.repositories.review_analytics import ReviewAnalyticsRepository
from app.repositories.reviews import ReviewRepository
from app.services.review_analytics_events import (
    supports_applied_fixed_metric,
    supports_review_analytics,
)

AGGREGATE_PROVIDER = "all"
GRANULARITY_DAY = "day"
GRANULARITY_ROLLING_7D = "rolling_7d"

DURATION_METRIC_KEYS = frozenset(
    {
        "pr_time_to_merge",
        "review_ready_to_merge",
        "time_to_first_human_reply",
    }
)
MERGE_GAP_METRIC_KEYS = frozenset(
    {
        "pr_time_to_merge",
        "review_ready_to_merge",
    }
)


@dataclass(frozen=True, slots=True)
class AnalyticsComputationResult:
    job_run_id: UUID
    window_start: datetime
    window_end: datetime
    rows_upserted: int


@dataclass(slots=True)
class _PrAggregate:
    repo_full_name: str
    pr_number: int
    repo_integration_id: UUID | None
    team_id: UUID | None
    opened_at: datetime | None = None
    ready_at: datetime | None = None
    merged_at: datetime | None = None
    ai_reviewed: bool = False
    earliest_ai_comment_at: datetime | None = None
    earliest_human_reply_at: datetime | None = None
    quality_feedback_events: list[tuple[datetime, str]] = field(default_factory=list)
    actionable_findings: list[tuple[datetime, str]] = field(default_factory=list)
    applied_or_fixed_findings: list[tuple[datetime, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _MetricValues:
    metric_key: str
    metric_value_num: float
    sample_size: int
    numerator: float | None = None
    denominator: float | None = None


async def compute_review_analytics(
    conn,
    *,
    window_days: int,
    window_end: datetime | None = None,
) -> AnalyticsComputationResult:
    settings = get_code_review_settings()
    rolling_days = settings.analytics_rolling_days
    end_instant = (window_end or datetime.now(tz=UTC)).astimezone(UTC)
    backfill_end_day = _utc_day_start(end_instant)
    backfill_start_day = backfill_end_day - timedelta(days=window_days - 1)
    data_load_start = backfill_start_day - timedelta(days=rolling_days - 1)
    data_load_end = _utc_day_end(backfill_end_day)
    job_run_id = uuid4()

    integration_repo = RepoIntegrationRepository(conn)
    integrations = [
        row
        for row in await integration_repo.list_all()
        if row.enabled and supports_review_analytics(row.git_provider)
    ]
    rows = await _build_metric_rows(
        conn,
        integrations=integrations,
        backfill_start_day=backfill_start_day,
        backfill_end_day=backfill_end_day,
        data_load_start=data_load_start,
        data_load_end=data_load_end,
        rolling_days=rolling_days,
        job_run_id=job_run_id,
    )
    analytics_repo = ReviewAnalyticsRepository(conn)
    count = await analytics_repo.upsert_metric_rows(rows)
    return AnalyticsComputationResult(
        job_run_id=job_run_id,
        window_start=backfill_start_day,
        window_end=data_load_end,
        rows_upserted=count,
    )


async def _build_metric_rows(
    conn,
    *,
    integrations: list[RepoIntegrationRow],
    backfill_start_day: datetime,
    backfill_end_day: datetime,
    data_load_start: datetime,
    data_load_end: datetime,
    rolling_days: int,
    job_run_id: UUID,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    if not integrations:
        return rows

    analytics_repo = ReviewAnalyticsRepository(conn)
    review_repo = ReviewRepository(conn)
    all_reviews = await review_repo.list_reviews(
        repo_full_names=[
            row.repo_full_name for row in integrations if row.repo_full_name
        ],
        limit=10000,
        offset=0,
    )

    integrations_by_provider: dict[str, list[RepoIntegrationRow]] = {}
    for integration in integrations:
        integrations_by_provider.setdefault(integration.git_provider, []).append(
            integration
        )

    provider_pr_maps: dict[str, dict[tuple[str, int], _PrAggregate]] = {}
    for provider, provider_integrations in integrations_by_provider.items():
        repo_full_names = [
            row.repo_full_name for row in provider_integrations if row.repo_full_name
        ]
        if not repo_full_names:
            continue
        events = await analytics_repo.list_engagement_events_between(
            provider=provider,
            repo_full_names=repo_full_names,
            after=data_load_start,
            before=data_load_end,
        )
        reviews = [
            review
            for review in all_reviews
            if review.provider == provider and review.repo_full_name in repo_full_names
        ]
        integration_by_repo = {row.repo_full_name: row for row in provider_integrations}
        provider_pr_maps[provider] = _aggregate_prs(
            events,
            reviews,
            integration_by_repo,
            data_load_end,
        )

    backfill_days = (backfill_end_day - backfill_start_day).days + 1
    for day_offset in range(backfill_days):
        day_start = backfill_start_day + timedelta(days=day_offset)
        day_end = _utc_day_end(day_start)
        rolling_start = day_start - timedelta(days=rolling_days - 1)
        rolling_end = day_end

        for provider, provider_integrations in integrations_by_provider.items():
            prs_map = provider_pr_maps.get(provider, {})
            if not prs_map:
                continue
            prs = list(prs_map.values())
            integration_by_repo = {
                row.repo_full_name: row for row in provider_integrations
            }

            dimension_scopes = _dimension_scopes(
                prs,
                provider_integrations,
                integration_by_repo,
            )
            for (
                dimension_key,
                scoped_prs,
                repo_integration_id,
                team_id,
                repo_full_name,
            ) in dimension_scopes:
                daily_metrics = _compute_metrics_for_window(
                    scoped_prs,
                    window_start=day_start,
                    window_end=day_end,
                    provider=provider,
                )
                rows.extend(
                    _metric_rows_for_bucket(
                        metrics=daily_metrics,
                        granularity=GRANULARITY_DAY,
                        window_start=day_start,
                        window_end=day_end,
                        provider=provider,
                        dimension_key=dimension_key,
                        repo_integration_id=repo_integration_id,
                        team_id=team_id,
                        repo_full_name=repo_full_name,
                        job_run_id=job_run_id,
                    )
                )

                rolling_metrics = _compute_metrics_for_window(
                    scoped_prs,
                    window_start=rolling_start,
                    window_end=rolling_end,
                    provider=provider,
                )
                rows.extend(
                    _metric_rows_for_bucket(
                        metrics=rolling_metrics,
                        granularity=GRANULARITY_ROLLING_7D,
                        window_start=rolling_start,
                        window_end=rolling_end,
                        provider=provider,
                        dimension_key=dimension_key,
                        repo_integration_id=repo_integration_id,
                        team_id=team_id,
                        repo_full_name=repo_full_name,
                        job_run_id=job_run_id,
                    )
                )

            aggregate_scopes = [
                scope for scope in dimension_scopes if not scope[0].startswith("repo:")
            ]
            if aggregate_scopes:
                merged_prs = _merge_provider_prs(
                    provider_pr_maps,
                    dimension_keys=[scope[0] for scope in aggregate_scopes],
                )
                for (
                    dimension_key,
                    _,
                    repo_integration_id,
                    team_id,
                    repo_full_name,
                ) in aggregate_scopes:
                    aggregate_prs = merged_prs.get(dimension_key, [])
                    daily_metrics = _compute_metrics_for_window(
                        aggregate_prs,
                        window_start=day_start,
                        window_end=day_end,
                        provider=AGGREGATE_PROVIDER,
                    )
                    rows.extend(
                        _metric_rows_for_bucket(
                            metrics=daily_metrics,
                            granularity=GRANULARITY_DAY,
                            window_start=day_start,
                            window_end=day_end,
                            provider=AGGREGATE_PROVIDER,
                            dimension_key=dimension_key,
                            repo_integration_id=repo_integration_id,
                            team_id=team_id,
                            repo_full_name=repo_full_name,
                            job_run_id=job_run_id,
                        )
                    )
                    rolling_metrics = _compute_metrics_for_window(
                        aggregate_prs,
                        window_start=rolling_start,
                        window_end=rolling_end,
                        provider=AGGREGATE_PROVIDER,
                    )
                    rows.extend(
                        _metric_rows_for_bucket(
                            metrics=rolling_metrics,
                            granularity=GRANULARITY_ROLLING_7D,
                            window_start=rolling_start,
                            window_end=rolling_end,
                            provider=AGGREGATE_PROVIDER,
                            dimension_key=dimension_key,
                            repo_integration_id=repo_integration_id,
                            team_id=team_id,
                            repo_full_name=repo_full_name,
                            job_run_id=job_run_id,
                        )
                    )

    return rows


def _dimension_scopes(
    prs: list[_PrAggregate],
    provider_integrations: list[RepoIntegrationRow],
    integration_by_repo: dict[str, RepoIntegrationRow],
) -> list[tuple[str, list[_PrAggregate], UUID | None, UUID | None, str]]:
    scopes: list[tuple[str, list[_PrAggregate], UUID | None, UUID | None, str]] = [
        ("all", prs, None, None, "")
    ]
    team_ids = sorted(
        {row.team_id for row in provider_integrations if row.team_id is not None}
    )
    for team_id in team_ids:
        scopes.append(
            (
                f"team:{team_id}",
                [pr for pr in prs if pr.team_id == team_id],
                None,
                team_id,
                "",
            )
        )
    for repo_full_name, integration in integration_by_repo.items():
        scopes.append(
            (
                f"repo:{integration.id}",
                [pr for pr in prs if pr.repo_full_name == repo_full_name],
                integration.id,
                integration.team_id,
                repo_full_name,
            )
        )
    return scopes


def _merge_provider_prs(
    provider_pr_maps: dict[str, dict[tuple[str, int], _PrAggregate]],
    *,
    dimension_keys: list[str],
) -> dict[str, list[_PrAggregate]]:
    merged: dict[str, list[_PrAggregate]] = {}
    for dimension_key in dimension_keys:
        scoped: list[_PrAggregate] = []
        team_id = (
            UUID(dimension_key.removeprefix("team:"))
            if dimension_key.startswith("team:")
            else None
        )
        for pr_map in provider_pr_maps.values():
            for pr in pr_map.values():
                if dimension_key == "all":
                    scoped.append(pr)
                elif dimension_key.startswith("team:") and pr.team_id == team_id:
                    scoped.append(pr)
        merged[dimension_key] = scoped
    return merged


def _aggregate_prs(
    events,
    reviews,
    integration_by_repo: dict[str, RepoIntegrationRow],
    data_load_end: datetime,
) -> dict[tuple[str, int], _PrAggregate]:
    prs: dict[tuple[str, int], _PrAggregate] = {}
    for event in events:
        key = (event.repo_full_name, event.pr_number)
        integration = integration_by_repo.get(event.repo_full_name)
        pr = prs.get(key)
        if pr is None:
            pr = _PrAggregate(
                repo_full_name=event.repo_full_name,
                pr_number=event.pr_number,
                repo_integration_id=(
                    integration.id if integration else event.repo_integration_id
                ),
                team_id=integration.team_id if integration else event.team_id,
            )
            prs[key] = pr
        if event.event_type == "pr_opened":
            pr.opened_at = _earlier(pr.opened_at, event.event_at)
        elif event.event_type == "pr_reopened":
            pr.opened_at = _earlier(pr.opened_at, event.event_at)
        elif event.event_type == "pr_ready_for_review":
            pr.ready_at = _earlier(pr.ready_at, event.event_at)
        elif event.event_type == "pr_merged":
            pr.merged_at = _earlier(pr.merged_at, event.event_at)
        elif event.event_type == "ai_comment_posted":
            pr.earliest_ai_comment_at = _earlier(
                pr.earliest_ai_comment_at,
                event.event_at,
            )
            if event.review_finding_id is not None:
                finding_id = str(event.review_finding_id)
                pr.actionable_findings.append((event.event_at, finding_id))
        elif event.event_type == "human_replied":
            pr.earliest_human_reply_at = _earlier(
                pr.earliest_human_reply_at,
                event.event_at,
            )
        elif event.event_type == "feedback_classified":
            feedback_group = str(event.normalized_json.get("feedback_group") or "")
            feedback_value = str(event.normalized_json.get("feedback_value") or "")
            if feedback_group == "quality_feedback" and feedback_value:
                pr.quality_feedback_events.append((event.event_at, feedback_value))
            if feedback_group == "resolution_feedback" and feedback_value:
                if (
                    feedback_value in {"applied", "fixed"}
                    and event.review_finding_id is not None
                ):
                    pr.applied_or_fixed_findings.append(
                        (event.event_at, str(event.review_finding_id))
                    )

    for review in reviews:
        if review.created_at > data_load_end:
            continue
        key = (review.repo_full_name, review.pr_number)
        integration = integration_by_repo.get(review.repo_full_name)
        pr = prs.get(key)
        if pr is None:
            pr = _PrAggregate(
                repo_full_name=review.repo_full_name,
                pr_number=review.pr_number,
                repo_integration_id=(
                    integration.id if integration else review.repo_integration_id
                ),
                team_id=integration.team_id if integration else review.team_id,
            )
            prs[key] = pr
        pr.ai_reviewed = True

    return prs


def _compute_metrics_for_window(
    prs: list[_PrAggregate],
    *,
    window_start: datetime,
    window_end: datetime,
    provider: str,
) -> list[_MetricValues]:
    ai_merged = [
        pr
        for pr in prs
        if pr.ai_reviewed and _in_time_range(pr.merged_at, window_start, window_end)
    ]
    pr_time_samples = [
        (pr.merged_at - pr.opened_at).total_seconds()
        for pr in ai_merged
        if pr.opened_at and pr.merged_at
    ]
    ready_time_samples = [
        (pr.merged_at - (pr.ready_at or pr.opened_at)).total_seconds()
        for pr in ai_merged
        if pr.merged_at and (pr.ready_at or pr.opened_at)
    ]
    first_reply_samples = [
        (pr.earliest_human_reply_at - pr.earliest_ai_comment_at).total_seconds()
        for pr in prs
        if pr.earliest_ai_comment_at
        and pr.earliest_human_reply_at
        and _in_time_range(pr.earliest_human_reply_at, window_start, window_end)
    ]

    helpful_count = 0
    rated_count = 0
    for pr in prs:
        for event_at, feedback_value in pr.quality_feedback_events:
            if not _in_time_range(event_at, window_start, window_end):
                continue
            rated_count += 1
            if feedback_value == "helpful":
                helpful_count += 1

    actionable_ids: set[str] = set()
    applied_fixed_ids: set[str] = set()
    for pr in prs:
        for event_at, finding_id in pr.actionable_findings:
            if _in_time_range(event_at, window_start, window_end):
                actionable_ids.add(finding_id)
        for event_at, finding_id in pr.applied_or_fixed_findings:
            if _in_time_range(event_at, window_start, window_end):
                applied_fixed_ids.add(finding_id)

    eligible_prs = [
        pr
        for pr in prs
        if pr.opened_at and _in_time_range(pr.opened_at, window_start, window_end)
    ]
    reviewed_prs = sum(1 for pr in eligible_prs if pr.ai_reviewed)

    metrics = [
        _MetricValues(
            metric_key="pr_time_to_merge",
            metric_value_num=_median_or_zero(pr_time_samples),
            sample_size=len(pr_time_samples),
        ),
        _MetricValues(
            metric_key="review_ready_to_merge",
            metric_value_num=_median_or_zero(ready_time_samples),
            sample_size=len(ready_time_samples),
        ),
        _MetricValues(
            metric_key="time_to_first_human_reply",
            metric_value_num=_median_or_zero(first_reply_samples),
            sample_size=len(first_reply_samples),
        ),
        _MetricValues(
            metric_key="helpful_rate",
            metric_value_num=_rate(helpful_count, rated_count),
            sample_size=rated_count,
            numerator=float(helpful_count),
            denominator=float(rated_count),
        ),
        _MetricValues(
            metric_key="ai_review_coverage",
            metric_value_num=_rate(reviewed_prs, len(eligible_prs)),
            sample_size=len(eligible_prs),
            numerator=float(reviewed_prs),
            denominator=float(len(eligible_prs)),
        ),
    ]

    include_applied_fixed = (
        provider == AGGREGATE_PROVIDER or supports_applied_fixed_metric(provider)
    )
    if include_applied_fixed:
        metrics.insert(
            -1,
            _MetricValues(
                metric_key="applied_or_fixed_findings_rate",
                metric_value_num=_rate(len(applied_fixed_ids), len(actionable_ids)),
                sample_size=len(actionable_ids),
                numerator=float(len(applied_fixed_ids)),
                denominator=float(len(actionable_ids)),
            ),
        )

    return metrics


def _metric_rows_for_bucket(
    *,
    metrics: list[_MetricValues],
    granularity: str,
    window_start: datetime,
    window_end: datetime,
    provider: str,
    dimension_key: str,
    repo_integration_id: UUID | None,
    team_id: UUID | None,
    repo_full_name: str,
    job_run_id: UUID,
) -> list[dict[str, object]]:
    return [
        _metric_row(
            metric_key=metric.metric_key,
            metric_value_num=metric.metric_value_num,
            sample_size=metric.sample_size,
            provider=provider,
            dimension_key=dimension_key,
            repo_integration_id=repo_integration_id,
            team_id=team_id,
            repo_full_name=repo_full_name,
            window_start=window_start,
            window_end=window_end,
            job_run_id=job_run_id,
            granularity=granularity,
            numerator=metric.numerator,
            denominator=metric.denominator,
        )
        for metric in metrics
    ]


def _metric_row(
    *,
    metric_key: str,
    metric_value_num: float,
    sample_size: int,
    provider: str,
    dimension_key: str,
    repo_integration_id: UUID | None,
    team_id: UUID | None,
    repo_full_name: str,
    window_start: datetime,
    window_end: datetime,
    job_run_id: UUID,
    granularity: str,
    numerator: float | None = None,
    denominator: float | None = None,
) -> dict[str, object]:
    return {
        "metric_key": metric_key,
        "provider": provider,
        "granularity": granularity,
        "window_start": window_start,
        "window_end": window_end,
        "dimension_key": dimension_key,
        "repo_integration_id": repo_integration_id,
        "team_id": team_id,
        "repo_full_name": repo_full_name,
        "metric_value_num": metric_value_num,
        "numerator": numerator,
        "denominator": denominator,
        "sample_size": sample_size,
        "dimensions_json": {
            "dimension_key": dimension_key,
            "provider": provider,
            "repo_full_name": repo_full_name,
            "team_id": str(team_id) if team_id else None,
            "repo_integration_id": (
                str(repo_integration_id) if repo_integration_id else None
            ),
        },
        "job_run_id": job_run_id,
    }


def gap_reason_for_metric(metric_key: str, sample_size: int) -> str | None:
    if sample_size > 0:
        return None
    if metric_key in MERGE_GAP_METRIC_KEYS:
        return "no_merges"
    return "no_data"


def is_low_sample(sample_size: int, threshold: int | None = None) -> bool:
    if sample_size <= 0:
        return False
    if threshold is None:
        threshold = get_code_review_settings().analytics_low_sample_threshold
    return sample_size < threshold


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _median_or_zero(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(median(values))


def _earlier(current: datetime | None, candidate: datetime) -> datetime:
    if current is None or candidate < current:
        return candidate
    return current


def _utc_day_start(value: datetime | date) -> datetime:
    if isinstance(value, datetime):
        value = value.astimezone(UTC).date()
    return datetime(value.year, value.month, value.day, tzinfo=UTC)


def _utc_day_end(day_start: datetime) -> datetime:
    return day_start + timedelta(days=1) - timedelta(microseconds=1)


def _in_time_range(
    timestamp: datetime | None,
    window_start: datetime,
    window_end: datetime,
) -> bool:
    if timestamp is None:
        return False
    normalized = timestamp.astimezone(UTC)
    return window_start <= normalized <= window_end


def _pr_in_utc_day(timestamp: datetime | None, day_start: datetime) -> bool:
    if timestamp is None:
        return False
    day_end = _utc_day_end(day_start)
    return _in_time_range(timestamp, day_start, day_end)
