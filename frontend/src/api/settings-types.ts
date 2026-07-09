export interface LlmProvider {
  id: string
  name: string
  provider_id: string
  base_url: string
  model: string
  opencode_model: string
  resolved_opencode_model: string
  is_default: boolean
  enabled: boolean
  api_token_configured: boolean
  created_at: string
  updated_at: string
}

export interface LlmProviderCreate {
  name: string
  provider_id: string
  base_url: string
  api_token?: string
  model: string
  opencode_model?: string
  is_default?: boolean
  enabled?: boolean
}

export interface LlmProviderUpdate {
  name?: string
  provider_id?: string
  base_url?: string
  api_token?: string
  model?: string
  opencode_model?: string
  is_default?: boolean
  enabled?: boolean
}

export interface GitConnection {
  id: string
  team_id: string
  git_provider: string
  instance_url: string
  auth_type: string
  external_account_id: string
  installation_id: number | null
  status: string
  connected_by_user_id: string | null
  connected_at: string
  revoked_at: string | null
  linked_repo_count: number
  active_linked_repo_count: number
  created_at: string
  updated_at: string
}

export interface GitConnectionCreate {
  git_provider: string
  instance_url?: string
  auth_type?: string
  external_account_id?: string
}

export type GitConnectionAuthType = "app" | "oauth"

export type GitCredentialMethod = "connection" | "pat"

export type GitInstanceUrlKind = "none" | "url" | "org" | "workspace"

export interface GitProviderCapabilities {
  git_provider: string
  connection_methods: GitConnectionAuthType[]
  repo_methods: GitCredentialMethod[]
  instance_url_kind: GitInstanceUrlKind
  pat_repo_only: boolean
  connection_method_stubs: GitConnectionAuthType[]
}

export interface GitProviderCapabilitiesListResponse {
  items: GitProviderCapabilities[]
}

export interface GitConnectionRevokeResponse {
  id: string
  revoked_at: string
  linked_repo_count: number
}

export interface GitHubAppStatus {
  configured: boolean
  slug: string
}

export interface GitHubAppInstallUrl {
  url: string
}

export interface GitHubOAuthAuthorizeRequest {
  client_id: string
  client_secret: string
}

export interface GitHubOAuthAuthorizeUrl {
  url: string
}

export interface GitHubOAuthRedirectUri {
  redirect_uri: string
}

export interface GitLabOAuthAuthorizeRequest {
  instance_url?: string
  client_id: string
  client_secret: string
}

export interface GitLabOAuthAuthorizeUrl {
  url: string
}

export interface GitLabOAuthRedirectUri {
  redirect_uri: string
}

export interface GitLabWebhookProvisionStatus {
  auto_provision_available: boolean
  public_api_base_url: string
}

export interface AdoOAuthAuthorizeRequest {
  organization: string
  tenant_id: string
  client_id: string
  client_secret: string
}

export interface AdoOAuthAuthorizeUrl {
  url: string
}

export interface AdoOAuthRedirectUri {
  redirect_uri: string
}

export interface AdoWebhookProvisionStatus {
  auto_provision_available: boolean
  public_api_base_url: string
}

export interface BitbucketOAuthAuthorizeRequest {
  workspace: string
  client_id: string
  client_secret: string
}

export interface BitbucketOAuthAuthorizeUrl {
  url: string
}

export interface BitbucketOAuthRedirectUri {
  redirect_uri: string
}

export interface BitbucketWebhookProvisionStatus {
  auto_provision_available: boolean
  public_api_base_url: string
}

export interface RemoteRepositoryItem {
  id: string
  full_name: string
  name: string
  url: string | null
}

export interface RepoIntegration {
  id: string
  team_id: string
  connection_id: string | null
  credential_method: GitCredentialMethod
  external_repo_id: string
  name: string
  git_provider: string
  repo_full_name: string
  llm_provider_id: string | null
  llm_provider_name: string | null
  system_prompt: string
  enabled: boolean
  connection_status: string | null
  github_webhook_secret_configured: boolean
  ado_organization: string
  ado_project: string
  ado_webhook_configured: boolean
  gitlab_base_url: string
  gitlab_webhook_secret_configured: boolean
  bitbucket_webhook_secret_configured: boolean
  bitbucket_dc_base_url: string
  bitbucket_dc_webhook_configured: boolean
  webhook_url: string
  created_at: string
  updated_at: string
}

export interface RepoIntegrationCreate {
  connection_id?: string
  token?: string
  external_repo_id?: string
  name?: string
  git_provider?: string
  repo_full_name?: string
  github_webhook_secret?: string
  ado_organization?: string
  ado_project?: string
  ado_webhook_username?: string
  ado_webhook_password?: string
  gitlab_base_url?: string
  gitlab_webhook_secret?: string
  bitbucket_webhook_secret?: string
  bitbucket_dc_base_url?: string
  bitbucket_dc_webhook_username?: string
  bitbucket_dc_webhook_password?: string
  system_prompt?: string
  llm_provider_id?: string | null
  enabled?: boolean
}

export interface GitConfigValidationResponse {
  ok: boolean
  message: string
  details?: Record<string, string> | null
}

export interface RepoIntegrationValidate {
  integration_id?: string | null
  connection_id?: string | null
  repo_full_name?: string
}

export interface RepoIntegrationUpdate {
  connection_id?: string
  external_repo_id?: string
  name?: string
  git_provider?: string
  repo_full_name?: string
  github_webhook_secret?: string
  ado_organization?: string
  ado_project?: string
  ado_webhook_username?: string
  ado_webhook_password?: string
  gitlab_base_url?: string
  gitlab_webhook_secret?: string
  bitbucket_webhook_secret?: string
  bitbucket_dc_base_url?: string
  bitbucket_dc_webhook_username?: string
  bitbucket_dc_webhook_password?: string
  system_prompt?: string
  llm_provider_id?: string | null
  clear_llm_provider_id?: boolean
  enabled?: boolean
}
