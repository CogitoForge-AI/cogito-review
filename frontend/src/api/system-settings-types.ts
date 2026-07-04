export interface SystemSettingsGeneral {
  organization_name: string
  frontend_url: string
  public_api_url: string
  session_ttl_seconds: number
}

export interface SystemSettingsReview {
  review_timeout_seconds: number
  opencode_agent: string
  opencode_log_level: string
  default_system_prompt: string
  stale_review_grace_seconds: number
}

export interface SystemSettingsAnalytics {
  analytics_rolling_days: number
  analytics_low_sample_threshold: number
  analytics_backfill_days: number
  analytics_rollup_interval_seconds: number
  usage_rollup_window_days: number
  usage_rollup_interval_seconds: number
}

export interface SystemSettingsRuntimeLimits {
  agent_mem_limit: string
  agent_cpus: number
  worker_concurrency: number
  agent_image: string
}

export interface SystemSettingsApplication {
  cors_origins: string[]
  recent_review_limit: number
}

export interface SystemSettingsGithubApp {
  configured: boolean
  github_app_id: string
  github_app_slug: string
  private_key_configured: boolean
  webhook_secret_configured: boolean
}

export interface SystemSettingsInfrastructure {
  runtime_provider: string
  workspace_root: string
  docker_host: string
  agent_network: string
  k8s_namespace: string
  k8s_run_namespace: string
  k8s_installation_ref: string
  k8s_runtime_policy_ref: string
  k8s_scaling_policy_ref: string
  auth_enabled: boolean
  bootstrap_org_admin_email: string
  metrics_enabled: boolean
  metrics_bind_host: string
  metrics_bind_port: number
  static_dir: string
  app_version: string
}

export interface SystemSettings {
  general: SystemSettingsGeneral
  review: SystemSettingsReview
  analytics: SystemSettingsAnalytics
  runtime_limits: SystemSettingsRuntimeLimits
  application: SystemSettingsApplication
  github_app: SystemSettingsGithubApp
  infrastructure: SystemSettingsInfrastructure
  updated_at: string
}

export interface SystemSettingsUpdate {
  organization_name?: string
  frontend_url?: string
  public_api_url?: string
  session_ttl_seconds?: number
  review_timeout_seconds?: number
  opencode_agent?: string
  opencode_log_level?: string
  default_system_prompt?: string
  stale_review_grace_seconds?: number
  analytics_rolling_days?: number
  analytics_low_sample_threshold?: number
  analytics_backfill_days?: number
  analytics_rollup_interval_seconds?: number
  usage_rollup_window_days?: number
  usage_rollup_interval_seconds?: number
  agent_mem_limit?: string
  agent_cpus?: number
  worker_concurrency?: number
  agent_image?: string
  cors_origins?: string[]
  recent_review_limit?: number
}

export interface SystemGithubAppUpdate {
  github_app_id: string
  github_app_slug: string
  github_app_private_key?: string
  github_app_webhook_secret?: string
}
