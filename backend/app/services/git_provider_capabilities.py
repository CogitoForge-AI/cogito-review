from __future__ import annotations

from coreview_shared.git.capabilities import (
    GitProviderCapabilities,
    list_all_capabilities,
)

from app.schemas.git_connection import (
    GitProviderCapabilitiesListResponse,
    GitProviderCapabilitiesResponse,
)


def to_capabilities_response(
    caps: GitProviderCapabilities,
) -> GitProviderCapabilitiesResponse:
    return GitProviderCapabilitiesResponse(
        git_provider=caps.git_provider,
        connection_methods=sorted(caps.connection_methods),
        repo_methods=sorted(caps.repo_methods),
        instance_url_kind=caps.instance_url_kind.value,
        pat_repo_only=caps.pat_repo_only,
        connection_method_stubs=sorted(caps.connection_method_stubs),
    )


def list_git_provider_capabilities() -> GitProviderCapabilitiesListResponse:
    items = [to_capabilities_response(caps) for caps in list_all_capabilities()]
    return GitProviderCapabilitiesListResponse(items=items)
