import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import close_db_pool, init_db_pool
from app.middleware.cors import DEFAULT_CORS_ORIGINS, set_runtime_cors_origins
from app.observability.server import start_metrics_server_if_enabled
from app.rbac.repositories import PermissionCache
from app.services.provider_resolution import sync_opencode_config_from_db
from app.services.system_settings import load_organization_settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    PermissionCache.invalidate()
    start_metrics_server_if_enabled()
    app.state.pool = await init_db_pool()
    async with app.state.pool.acquire() as conn:
        try:
            settings = await load_organization_settings(conn)
            cors_origins = set_runtime_cors_origins(list(settings.cors_origins))
            app.state.cors_origins = cors_origins
            await sync_opencode_config_from_db(conn)
        except Exception:
            logger.warning(
                "Failed to load organization settings at startup; using default CORS",
                exc_info=True,
            )
            cors_origins = set_runtime_cors_origins(list(DEFAULT_CORS_ORIGINS))
            app.state.cors_origins = cors_origins
    yield
    await close_db_pool()
