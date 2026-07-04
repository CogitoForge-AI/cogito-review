"""Celery application and worker entrypoint wiring."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import TypeVar

from celery import Celery
from celery.concurrency.prefork import TaskPool
from celery.concurrency.prefork import process_destructor as celery_process_destructor
from celery.concurrency.prefork import process_initializer as celery_process_initializer

from app.config import get_code_review_settings

logger = logging.getLogger(__name__)
T = TypeVar("T")

infra_settings = get_code_review_settings()

celery_app = Celery(
    "code_review",
    broker=infra_settings.celery_broker_url,
    backend=infra_settings.celery_broker_url,
    include=["app.jobs.review", "app.jobs.review_analytics", "app.jobs.usage_metrics"],
)

_runner: asyncio.Runner | None = None
_worker_org_settings = None

_DEFAULT_REVIEW_TIMEOUT_SECONDS = 600
_DEFAULT_ANALYTICS_ROLLUP_INTERVAL_SECONDS = 86400
_DEFAULT_ANALYTICS_BACKFILL_DAYS = 30
_DEFAULT_USAGE_ROLLUP_INTERVAL_SECONDS = 86400
_DEFAULT_USAGE_ROLLUP_WINDOW_DAYS = 30
_DEFAULT_WORKER_CONCURRENCY = 1

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    worker_pool="app.jobs.celery_app:AsyncioTaskPool",
    worker_concurrency=_DEFAULT_WORKER_CONCURRENCY,
    task_soft_time_limit=_DEFAULT_REVIEW_TIMEOUT_SECONDS,
    task_time_limit=_DEFAULT_REVIEW_TIMEOUT_SECONDS + 60,
    beat_schedule={
        "review-analytics-recompute": {
            "task": "review.analytics.recompute",
            "schedule": _DEFAULT_ANALYTICS_ROLLUP_INTERVAL_SECONDS,
            "args": (_DEFAULT_ANALYTICS_BACKFILL_DAYS, None),
        },
        "usage-metrics-recompute": {
            "task": "usage.metrics.recompute",
            "schedule": _DEFAULT_USAGE_ROLLUP_INTERVAL_SECONDS,
            "args": (_DEFAULT_USAGE_ROLLUP_WINDOW_DAYS, None),
        },
    },
)


def _load_worker_org_settings():
    global _worker_org_settings
    if _worker_org_settings is not None:
        return _worker_org_settings
    if _runner is None:
        msg = "Worker async runtime is not initialized"
        raise RuntimeError(msg)
    from app.services.system_settings import ensure_organization_settings

    _worker_org_settings = _runner.run(ensure_organization_settings())
    return _worker_org_settings


def configure_celery_from_org_settings() -> None:
    org = _load_worker_org_settings()
    celery_app.conf.update(
        worker_concurrency=org.worker_concurrency,
        task_soft_time_limit=org.review_timeout_seconds,
        task_time_limit=org.review_timeout_seconds + 60,
        beat_schedule={
            "review-analytics-recompute": {
                "task": "review.analytics.recompute",
                "schedule": org.analytics_rollup_interval_seconds,
                "args": (org.analytics_backfill_days, None),
            },
            "usage-metrics-recompute": {
                "task": "usage.metrics.recompute",
                "schedule": org.usage_rollup_interval_seconds,
                "args": (org.usage_rollup_window_days, None),
            },
        },
    )


def run_worker_async(coro: Coroutine[object, object, T]) -> T:
    """Run a coroutine on the worker child process event loop."""
    if _runner is None:
        msg = "Worker async runtime is not initialized"
        raise RuntimeError(msg)
    return _runner.run(coro)


def get_worker_loop() -> asyncio.AbstractEventLoop:
    """Return the worker event loop for sync code that needs loop APIs."""
    if _runner is None:
        msg = "Worker async runtime is not initialized"
        raise RuntimeError(msg)
    return _runner.get_loop()


def _init_worker_process(app, hostname: str) -> None:
    """Initialize Celery child process state and bind one asyncio loop."""
    global _runner, _worker_org_settings

    celery_process_initializer(app, hostname)
    if _runner is not None:
        return

    from app.database import init_db_pool

    _runner = asyncio.Runner()
    _runner.run(init_db_pool())
    _worker_org_settings = None
    configure_celery_from_org_settings()


def _shutdown_worker_process(pid: int, exitcode: int) -> None:
    """Close DB pool and tear down the worker asyncio loop."""
    global _runner, _worker_org_settings

    try:
        if _runner is not None:
            from app.database import close_db_pool

            _runner.run(close_db_pool())
            _runner.close()
            _runner = None
            _worker_org_settings = None
    finally:
        celery_process_destructor(pid, exitcode)


class AsyncioTaskPool(TaskPool):
    """Prefork pool that runs worker entrypoint hooks in each child process."""

    def on_start(self) -> None:
        from billiard import forking_enable

        forking_enable(self.forking_enable)
        pool_cls = self.BlockingPool if self.options.get("threads", True) else self.Pool
        proc_alive_timeout = (
            self.app.conf.worker_proc_alive_timeout if self.app else None
        )
        pool = self._pool = pool_cls(
            processes=self.limit,
            initializer=_init_worker_process,
            on_process_exit=_shutdown_worker_process,
            enable_timeouts=True,
            synack=False,
            proc_alive_timeout=proc_alive_timeout,
            **self.options,
        )

        self.on_apply = pool.apply_async
        self.maintain_pool = pool.maintain_pool
        self.terminate_job = pool.terminate_job
        self.grow = pool.grow
        self.shrink = pool.shrink
        self.flush = getattr(pool, "flush", None)


class CogitoReviewWorker(celery_app.Worker):
    """Worker program with asyncio runtime injected into prefork child processes."""

    pool_cls = AsyncioTaskPool


celery_app.Worker = CogitoReviewWorker
