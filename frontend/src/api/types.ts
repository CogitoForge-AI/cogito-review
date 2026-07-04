export interface HealthResponse {
  status: string
  db: string
  version: string
}

export interface ReviewFinding {
  id: string
  severity: string
  file_path: string | null
  line_start: number | null
  line_end: number | null
  title: string
  body: string
  code_url: string | null
  feedback_state: "unrated" | "helpful" | "not_helpful"
  created_at: string
}

export type ReviewType = "full_review" | "followup"

export interface Review {
  id: string
  provider: string
  repo_full_name: string
  pr_number: number
  pr_title: string
  pr_url: string
  pr_author: string
  head_sha: string
  base_sha: string
  base_ref: string
  head_ref: string
  status: string
  delivery_id: string | null
  repo_integration_id: string | null
  team_id: string
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  findings_count: number
  summary_comment_posted: boolean
  inline_comments_posted: number
  inline_comments_skipped: number
  findings: ReviewFinding[]
  review_type: ReviewType
  parent_review_id: string | null
  comment_kind: "inline" | "summary" | null
  thread_root_remote_comment_id: string | null
  trigger_remote_comment_id: string | null
  trigger_body: string | null
  trigger_actor_login: string | null
  response_remote_comment_id: string | null
  response_body: string | null
}

export interface ReviewList {
  items: Review[]
  total: number
}

export interface ReviewAnalyticsMetric {
  metric_key: string
  provider: string
  granularity: string
  window_start: string
  window_end: string
  dimension_key: string
  repo_integration_id: string | null
  team_id: string | null
  repo_full_name: string
  metric_value_num: number | null
  numerator: number | null
  denominator: number | null
  sample_size: number
  low_sample: boolean
  dimensions_json: Record<string, unknown>
  job_run_id: string
  computed_at: string
}

export interface ReviewAnalyticsSnapshot {
  job_run_id: string
  computed_at: string
  window_start: string
  window_end: string
  items: ReviewAnalyticsMetric[]
}

export interface ReviewAnalyticsRecomputeRequest {
  window_days: number
  window_end?: string | null
}

export interface ReviewAnalyticsRecomputeResponse {
  task_id: string
  window_days: number
  window_end: string | null
}

export interface ReviewAnalyticsHistoryPoint {
  metric_key: string
  provider: string
  dimension_key: string
  repo_integration_id: string | null
  team_id: string | null
  repo_full_name: string
  bucket_date: string
  metric_value_num: number | null
  numerator: number | null
  denominator: number | null
  sample_size: number
  low_sample: boolean
  gap_reason: string | null
  computed_at: string
  window_start: string
  window_end: string
}

export interface ReviewAnalyticsHistory {
  metric_key: string
  scope: string
  team_id: string | null
  repo_integration_id: string | null
  range_start: string
  range_end: string
  items: ReviewAnalyticsHistoryPoint[]
}
