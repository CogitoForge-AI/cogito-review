from fastapi import APIRouter

from app.schemas.git_connection import GitProviderCapabilitiesListResponse
from app.services.git_provider_capabilities import list_git_provider_capabilities

router = APIRouter()


@router.get("/capabilities", response_model=GitProviderCapabilitiesListResponse)
async def get_git_provider_capabilities() -> GitProviderCapabilitiesListResponse:
    return list_git_provider_capabilities()
