from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.pagination import PaginatedResponse


class GitConnectionResponse(BaseModel):
    id: UUID
    team_id: UUID
    git_provider: str
    instance_url: str
    auth_type: str
    external_account_id: str
    installation_id: int | None
    status: str
    connected_by_user_id: UUID | None
    connected_at: datetime
    revoked_at: datetime | None
    linked_repo_count: int = 0
    active_linked_repo_count: int = 0
    created_at: datetime
    updated_at: datetime


class GitConnectionListResponse(PaginatedResponse[GitConnectionResponse]):
    pass


class GitConnectionCreate(BaseModel):
    git_provider: str = Field(min_length=1, max_length=32)
    instance_url: str = Field(default="", max_length=512)
    auth_type: str = Field(min_length=1, max_length=32)
    external_account_id: str = Field(default="", max_length=256)


class GitConnectionRevokeResponse(BaseModel):
    id: UUID
    revoked_at: datetime
    linked_repo_count: int


class RemoteRepositoryItem(BaseModel):
    id: str
    full_name: str
    name: str
    url: str | None = None


class RemoteRepositoryListResponse(PaginatedResponse[RemoteRepositoryItem]):
    pass


class GitHubAppInstallUrlResponse(BaseModel):
    url: str


class GitHubAppStatusResponse(BaseModel):
    configured: bool
    slug: str = ""


class GitHubOAuthAuthorizeRequest(BaseModel):
    client_id: str = Field(min_length=1, max_length=256)
    client_secret: str = Field(min_length=1, max_length=512)


class GitHubOAuthAuthorizeUrlResponse(BaseModel):
    url: str


class GitHubOAuthRedirectUriResponse(BaseModel):
    redirect_uri: str


class GitLabOAuthAuthorizeRequest(BaseModel):
    instance_url: str = Field(default="", max_length=512)
    client_id: str = Field(min_length=1, max_length=256)
    client_secret: str = Field(min_length=1, max_length=512)


class GitLabOAuthAuthorizeUrlResponse(BaseModel):
    url: str


class GitLabOAuthRedirectUriResponse(BaseModel):
    redirect_uri: str


class GitLabWebhookProvisionStatusResponse(BaseModel):
    auto_provision_available: bool
    public_api_base_url: str = ""


class AdoOAuthAuthorizeRequest(BaseModel):
    organization: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=128)
    client_id: str = Field(min_length=1, max_length=256)
    client_secret: str = Field(min_length=1, max_length=512)


class AdoOAuthAuthorizeUrlResponse(BaseModel):
    url: str


class AdoOAuthRedirectUriResponse(BaseModel):
    redirect_uri: str


class AdoWebhookProvisionStatusResponse(BaseModel):
    auto_provision_available: bool
    public_api_base_url: str = ""


class BitbucketOAuthAuthorizeRequest(BaseModel):
    workspace: str = Field(min_length=1, max_length=128)
    client_id: str = Field(min_length=1, max_length=256)
    client_secret: str = Field(min_length=1, max_length=512)


class BitbucketOAuthAuthorizeUrlResponse(BaseModel):
    url: str


class BitbucketOAuthRedirectUriResponse(BaseModel):
    redirect_uri: str


class BitbucketWebhookProvisionStatusResponse(BaseModel):
    auto_provision_available: bool
    public_api_base_url: str = ""


class GitProviderCapabilitiesResponse(BaseModel):
    git_provider: str
    connection_methods: list[str]
    repo_methods: list[str]
    instance_url_kind: str
    pat_repo_only: bool
    connection_method_stubs: list[str] = []


class GitProviderCapabilitiesListResponse(BaseModel):
    items: list[GitProviderCapabilitiesResponse]
