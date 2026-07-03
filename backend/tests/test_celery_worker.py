from celery import concurrency as celery_concurrency

from app.jobs.celery_app import AsyncioTaskPool, CogitoReviewWorker, celery_app


def test_celery_app_uses_custom_worker_class() -> None:
    assert celery_app.Worker is CogitoReviewWorker


def test_custom_worker_uses_asyncio_task_pool() -> None:
    assert CogitoReviewWorker.pool_cls is AsyncioTaskPool


def test_worker_pool_config_resolves_to_asyncio_task_pool() -> None:
    pool_cls = celery_app.either("worker_pool", None, None)
    assert celery_concurrency.get_implementation(pool_cls) is AsyncioTaskPool
