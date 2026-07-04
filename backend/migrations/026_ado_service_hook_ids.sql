-- migrate:up

ALTER TABLE repo_integrations
  ADD COLUMN IF NOT EXISTS ado_service_hook_ids JSONB NOT NULL DEFAULT '[]'::jsonb;

-- migrate:down

ALTER TABLE repo_integrations
  DROP COLUMN IF EXISTS ado_service_hook_ids;
