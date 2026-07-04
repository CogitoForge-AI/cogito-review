-- migrate:up

ALTER TABLE repo_integrations
  ADD COLUMN IF NOT EXISTS credential_method TEXT NOT NULL DEFAULT 'connection',
  ADD COLUMN IF NOT EXISTS encrypted_token JSONB NOT NULL DEFAULT '{}';

ALTER TABLE repo_integrations
  ALTER COLUMN connection_id DROP NOT NULL;

-- Migrate PAT connection tokens onto linked repo integrations.
UPDATE repo_integrations ri
SET
  credential_method = 'pat',
  connection_id = NULL,
  encrypted_token = gpc.encrypted_secrets
FROM git_provider_connections gpc
WHERE ri.connection_id = gpc.id
  AND gpc.auth_type = 'pat';

DELETE FROM git_provider_connections
WHERE auth_type = 'pat';

ALTER TABLE repo_integrations
  DROP CONSTRAINT IF EXISTS repo_integrations_credential_method_check;

ALTER TABLE repo_integrations
  ADD CONSTRAINT repo_integrations_credential_method_check
  CHECK (credential_method IN ('connection', 'pat'));

ALTER TABLE repo_integrations
  DROP CONSTRAINT IF EXISTS repo_integrations_credential_shape_check;

ALTER TABLE repo_integrations
  ADD CONSTRAINT repo_integrations_credential_shape_check
  CHECK (
    (
      credential_method = 'connection'
      AND connection_id IS NOT NULL
      AND encrypted_token = '{}'::jsonb
    )
    OR (
      credential_method = 'pat'
      AND connection_id IS NULL
      AND encrypted_token <> '{}'::jsonb
      AND COALESCE(encrypted_token->>'token', '') <> ''
    )
  );

ALTER TABLE git_provider_connections
  DROP CONSTRAINT IF EXISTS git_provider_connections_auth_type_check;

ALTER TABLE git_provider_connections
  ADD CONSTRAINT git_provider_connections_auth_type_check
  CHECK (auth_type IN ('app', 'oauth'));

-- migrate:down

ALTER TABLE git_provider_connections
  DROP CONSTRAINT IF EXISTS git_provider_connections_auth_type_check;

ALTER TABLE repo_integrations
  DROP CONSTRAINT IF EXISTS repo_integrations_credential_shape_check;

ALTER TABLE repo_integrations
  DROP CONSTRAINT IF EXISTS repo_integrations_credential_method_check;

-- PAT repos cannot be restored to connections without manual data repair.
DELETE FROM repo_integrations
WHERE credential_method = 'pat';

ALTER TABLE repo_integrations
  DROP COLUMN IF EXISTS credential_method,
  DROP COLUMN IF EXISTS encrypted_token;

ALTER TABLE repo_integrations
  ALTER COLUMN connection_id SET NOT NULL;
