from __future__ import annotations

from fastapi.middleware.cors import CORSMiddleware

DEFAULT_CORS_ORIGINS = ["http://localhost:5173"]
_runtime_cors_origins: list[str] = list(DEFAULT_CORS_ORIGINS)


def get_runtime_cors_origins() -> list[str]:
    return _runtime_cors_origins


def set_runtime_cors_origins(origins: list[str]) -> list[str]:
    resolved = list(origins) if origins else list(DEFAULT_CORS_ORIGINS)
    _runtime_cors_origins.clear()
    _runtime_cors_origins.extend(resolved)
    return resolved


class OrganizationCORSMiddleware(CORSMiddleware):
    """CORS middleware whose allowed origins are updated from organization settings."""

    def __init__(self, app) -> None:
        super().__init__(
            app,
            allow_origins=get_runtime_cors_origins(),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
