import asyncpg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.bitbucket_webhook_provisioning import BitbucketWebhookProvisionError
from app.services.git_credential_validation import GitCredentialValidationError
from app.services.gitlab_webhook_provisioning import GitLabWebhookProvisionError


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(GitCredentialValidationError)
    async def git_credential_validation_handler(
        _request: Request, exc: GitCredentialValidationError
    ) -> JSONResponse:
        result = exc.result
        return JSONResponse(
            status_code=400,
            content={
                "detail": {
                    "error_code": result.error_code,
                    "message": result.message,
                    "details": result.details or {},
                }
            },
        )

    @app.exception_handler(GitLabWebhookProvisionError)
    async def gitlab_webhook_provision_handler(
        _request: Request, exc: GitLabWebhookProvisionError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={
                "detail": {
                    "error_code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(BitbucketWebhookProvisionError)
    async def bitbucket_webhook_provision_handler(
        _request: Request, exc: BitbucketWebhookProvisionError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={
                "detail": {
                    "error_code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(asyncpg.PostgresError)
    async def postgres_error_handler(
        _request: Request, exc: asyncpg.PostgresError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": "Database error", "type": type(exc).__name__},
        )
