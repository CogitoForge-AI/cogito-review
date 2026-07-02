from app.jobs.celery_app import AsyncioTaskPool, CogitoReviewWorker, celery_app


def test_celery_app_uses_custom_worker_class() -> None:
    assert celery_app.Worker is CogitoReviewWorker


def test_custom_worker_uses_asyncio_task_pool() -> None:
    assert CogitoReviewWorker.pool_cls is AsyncioTaskPool
