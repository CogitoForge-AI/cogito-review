-- migrate:up

DROP INDEX IF EXISTS git_provider_connections_active_unique_idx;

CREATE UNIQUE INDEX IF NOT EXISTS git_provider_connections_active_unique_idx
  ON git_provider_connections (team_id, git_provider, instance_url, auth_type)
  WHERE revoked_at IS NULL;

-- migrate:down

DROP INDEX IF EXISTS git_provider_connections_active_unique_idx;

CREATE UNIQUE INDEX IF NOT EXISTS git_provider_connections_active_unique_idx
  ON git_provider_connections (team_id, git_provider, instance_url)
  WHERE revoked_at IS NULL;
