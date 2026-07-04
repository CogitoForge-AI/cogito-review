-- migrate:up

CREATE TABLE IF NOT EXISTS organization_settings (
  organization_id UUID PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
  review_timeout_seconds INT NOT NULL DEFAULT 600,
  opencode_agent TEXT NOT NULL DEFAULT 'code-reviewer',
  opencode_log_level TEXT NOT NULL DEFAULT 'INFO',
  default_system_prompt TEXT NOT NULL DEFAULT '',
  stale_review_grace_seconds INT NOT NULL DEFAULT 120,
  analytics_rolling_days INT NOT NULL DEFAULT 7,
  analytics_low_sample_threshold INT NOT NULL DEFAULT 5,
  analytics_backfill_days INT NOT NULL DEFAULT 30,
  analytics_rollup_interval_seconds INT NOT NULL DEFAULT 86400,
  usage_rollup_window_days INT NOT NULL DEFAULT 30,
  usage_rollup_interval_seconds INT NOT NULL DEFAULT 86400,
  session_ttl_seconds INT NOT NULL DEFAULT 86400,
  frontend_url TEXT NOT NULL DEFAULT 'http://localhost:5173',
  public_api_url TEXT NOT NULL DEFAULT '',
  agent_mem_limit TEXT NOT NULL DEFAULT '1g',
  agent_cpus REAL NOT NULL DEFAULT 1.0,
  worker_concurrency INT NOT NULL DEFAULT 1,
  agent_image TEXT NOT NULL DEFAULT 'cogito-review-agent:dev',
  cors_origins TEXT[] NOT NULL DEFAULT ARRAY['http://localhost:5173']::TEXT[],
  recent_review_limit INT NOT NULL DEFAULT 5,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS organization_github_app (
  organization_id UUID PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
  github_app_id TEXT NOT NULL DEFAULT '',
  github_app_slug TEXT NOT NULL DEFAULT '',
  github_app_private_key_encrypted TEXT NOT NULL DEFAULT '',
  github_app_webhook_secret_encrypted TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO organization_settings (organization_id)
VALUES ('00000000-0000-4000-8000-000000000001')
ON CONFLICT (organization_id) DO NOTHING;

-- migrate:down

DROP TABLE IF EXISTS organization_github_app;
DROP TABLE IF EXISTS organization_settings;
