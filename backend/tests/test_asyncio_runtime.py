import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app.jobs.celery_app import (
    _init_worker_process,
    _shutdown_worker_process,
    get_worker_loop,
    run_worker_async,
)


@pytest.fixture
def worker_runtime() -> None:
    with (
        patch("app.jobs.celery_app.celery_process_initializer"),
        patch("app.jobs.celery_app.celery_process_destructor"),
        patch("app.database.init_db_pool", new_callable=AsyncMock),
        patch("app.database.close_db_pool", new_callable=AsyncMock),
    ):
        _init_worker_process(app=None, hostname="test-worker")
        try:
            yield
        finally:
            _shutdown_worker_process(pid=0, exitcode=0)


def test_run_worker_async_requires_initialized_runtime() -> None:
    async def noop() -> None:
        return None

    coro = noop()
    try:
        with pytest.raises(RuntimeError, match="not initialized"):
            run_worker_async(coro)
    finally:
        coro.close()


def test_runner_reuses_same_loop_across_runs(worker_runtime: None) -> None:
    loop_ids: list[int] = []

    async def record_loop() -> None:
        loop_ids.append(id(asyncio.get_running_loop()))

    run_worker_async(record_loop())
    run_worker_async(record_loop())

    assert len(loop_ids) == 2
    assert loop_ids[0] == loop_ids[1]
    assert id(get_worker_loop()) == loop_ids[0]


def test_init_is_idempotent(worker_runtime: None) -> None:
    loop = get_worker_loop()
    with patch("app.jobs.celery_app.celery_process_initializer"):
        _init_worker_process(app=None, hostname="test-worker")
    assert id(get_worker_loop()) == id(loop)


def test_shutdown_allows_reinit() -> None:
    with (
        patch("app.jobs.celery_app.celery_process_initializer"),
        patch("app.jobs.celery_app.celery_process_destructor"),
        patch("app.database.init_db_pool", new_callable=AsyncMock),
        patch("app.database.close_db_pool", new_callable=AsyncMock),
    ):
        _init_worker_process(app=None, hostname="test-worker")
        first_loop = get_worker_loop()
        _shutdown_worker_process(pid=0, exitcode=0)

        _init_worker_process(app=None, hostname="test-worker")
        second_loop = get_worker_loop()
        _shutdown_worker_process(pid=0, exitcode=0)

    assert id(first_loop) != id(second_loop)
