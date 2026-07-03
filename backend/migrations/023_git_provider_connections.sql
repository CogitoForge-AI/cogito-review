-- migrate:up

CREATE TABLE IF NOT EXISTS git_provider_connections (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
  git_provider TEXT NOT NULL,
  instance_url TEXT NOT NULL DEFAULT '',
  auth_type TEXT NOT NULL,
  external_account_id TEXT NOT NULL DEFAULT '',
  installation_id BIGINT,
  encrypted_secrets JSONB NOT NULL DEFAULT '{}',
  connected_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
  connected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS git_provider_connections_active_unique_idx
  ON git_provider_connections (team_id, git_provider, instance_url)
  WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_git_provider_connections_team_id
  ON git_provider_connections (team_id);

ALTER TABLE repo_integrations
  ADD COLUMN IF NOT EXISTS connection_id UUID
    REFERENCES git_provider_connections(id) ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS external_repo_id TEXT NOT NULL DEFAULT '';

-- Backfill one connection per (team, provider, instance) from existing integrations.
WITH grouped AS (
  SELECT
    team_id,
    git_provider,
    CASE
      WHEN git_provider = 'gitlab' THEN COALESCE(NULLIF(TRIM(gitlab_base_url), ''), '')
      WHEN git_provider = 'bitbucket-dc' THEN COALESCE(NULLIF(TRIM(bitbucket_dc_base_url), ''), '')
      ELSE ''
    END AS instance_url,
    MAX(
      COALESCE(
        NULLIF(github_token, ''),
        NULLIF(gitlab_token, ''),
        NULLIF(ado_pat, ''),
        NULLIF(bitbucket_token, ''),
        NULLIF(bitbucket_dc_token, '')
      )
    ) AS token_value
  FROM repo_integrations
  GROUP BY 1, 2, 3
),
inserted AS (
  INSERT INTO git_provider_connections (
    team_id,
    git_provider,
    instance_url,
    auth_type,
    encrypted_secrets
  )
  SELECT
    team_id,
    git_provider,
    instance_url,
    'pat',
    CASE
      WHEN token_value IS NOT NULL AND token_value <> ''
      THEN jsonb_build_object('token', token_value)
      ELSE '{}'::jsonb
    END
  FROM grouped
  RETURNING id, team_id, git_provider, instance_url
)
UPDATE repo_integrations ri
SET connection_id = ins.id
FROM inserted ins
WHERE ri.team_id = ins.team_id
  AND ri.git_provider = ins.git_provider
  AND CASE
    WHEN ri.git_provider = 'gitlab' THEN COALESCE(NULLIF(TRIM(ri.gitlab_base_url), ''), '')
    WHEN ri.git_provider = 'bitbucket-dc' THEN COALESCE(NULLIF(TRIM(ri.bitbucket_dc_base_url), ''), '')
    ELSE ''
  END = ins.instance_url;

-- Disable integrations linked to connections without a usable token.
UPDATE repo_integrations ri
SET enabled = false
FROM git_provider_connections gpc
WHERE ri.connection_id = gpc.id
  AND (
    gpc.encrypted_secrets = '{}'::jsonb
    OR COALESCE(gpc.encrypted_secrets->>'token', '') = ''
  );

ALTER TABLE repo_integrations
  ALTER COLUMN connection_id SET NOT NULL;

ALTER TABLE repo_integrations
  DROP COLUMN IF EXISTS github_token,
  DROP COLUMN IF EXISTS gitlab_token,
  DROP COLUMN IF EXISTS ado_pat,
  DROP COLUMN IF EXISTS bitbucket_token,
  DROP COLUMN IF EXISTS bitbucket_dc_token;

INSERT INTO rbac_actions (key, display_name) VALUES
  ('git_connection.manage', 'Manage Git Connections')
ON CONFLICT (key) DO NOTHING;

INSERT INTO rbac_role_permissions (role_id, action_id, resource_scope_id, allowed)
SELECT r.id, a.id, s.id, true
FROM rbac_roles r
CROSS JOIN rbac_actions a
CROSS JOIN rbac_resource_scopes s
WHERE r.key = 'org_admin'
  AND a.key = 'git_connection.manage'
ON CONFLICT (role_id, action_id, resource_scope_id) DO NOTHING;

INSERT INTO rbac_role_permissions (role_id, action_id, resource_scope_id, allowed)
SELECT r.id, a.id, s.id, true
FROM rbac_roles r
CROSS JOIN rbac_actions a
CROSS JOIN rbac_resource_scopes s
WHERE r.key = 'team_admin'
  AND s.key = 'team'
  AND a.key = 'git_connection.manage'
ON CONFLICT (role_id, action_id, resource_scope_id) DO NOTHING;

-- migrate:down

DELETE FROM rbac_role_permissions
WHERE action_id IN (
  SELECT id FROM rbac_actions WHERE key = 'git_connection.manage'
);

DELETE FROM rbac_actions WHERE key = 'git_connection.manage';

ALTER TABLE repo_integrations
  ADD COLUMN IF NOT EXISTS github_token TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS gitlab_token TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS ado_pat TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS bitbucket_token TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS bitbucket_dc_token TEXT NOT NULL DEFAULT '';

UPDATE repo_integrations ri
SET
  github_token = CASE
    WHEN ri.git_provider = 'github' THEN COALESCE(gpc.encrypted_secrets->>'token', '')
    ELSE ri.github_token
  END,
  gitlab_token = CASE
    WHEN ri.git_provider = 'gitlab' THEN COALESCE(gpc.encrypted_secrets->>'token', '')
    ELSE ri.gitlab_token
  END,
  ado_pat = CASE
    WHEN ri.git_provider = 'azure-devops' THEN COALESCE(gpc.encrypted_secrets->>'token', '')
    ELSE ri.ado_pat
  END,
  bitbucket_token = CASE
    WHEN ri.git_provider = 'bitbucket' THEN COALESCE(gpc.encrypted_secrets->>'token', '')
    ELSE ri.bitbucket_token
  END,
  bitbucket_dc_token = CASE
    WHEN ri.git_provider = 'bitbucket-dc' THEN COALESCE(gpc.encrypted_secrets->>'token', '')
    ELSE ri.bitbucket_dc_token
  END
FROM git_provider_connections gpc
WHERE ri.connection_id = gpc.id;

ALTER TABLE repo_integrations
  DROP COLUMN IF EXISTS connection_id,
  DROP COLUMN IF EXISTS external_repo_id;

DROP TABLE IF EXISTS git_provider_connections;
