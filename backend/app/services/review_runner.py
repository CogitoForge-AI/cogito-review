import logging

from app.config import get_code_review_settings, get_settings
from app.database import run_with_connection
from app.observability.metrics import (
    increment_review_dispatch,
    increment_review_dispatch_error,
)
from app.providers.factory import build_runtime_provider
from app.services.review_job_prepare import prepare_review_execution
from app.services.system_settings import ensure_organization_settings

logger = logging.getLogger(__name__)


async def dispatch_review_job(review_id: str) -> bool:
    """Load review config from DB and submit execution to the configured backend.

    Returns True when the worker should wait for agent completion (Docker mode).
    Returns False when submission is async (Kubernetes mode).
    """
    settings = get_settings()
    infra = get_code_review_settings()
    request = await run_with_connection(prepare_review_execution, review_id)
    org_settings = await run_with_connection(ensure_organization_settings)

    runtime = build_runtime_provider(
        infra=infra,
        app_settings=settings,
        org_settings=org_settings,
    )
    try:
        result = await runtime.submit_execution(request)
    except Exception:
        increment_review_dispatch_error()
        raise
    if not result.accepted:
        increment_review_dispatch_error()
        msg = f"Execution submission rejected for review {review_id}"
        raise RuntimeError(msg)

    increment_review_dispatch(result.backend_kind)

    if result.waits_for_completion:
        logger.info("Review %s finished in agent container", review_id)
    else:
        logger.info(
            "Review %s submitted to %s (%s)",
            review_id,
            result.backend_kind,
            result.external_ref,
        )
    return result.waits_for_completion
