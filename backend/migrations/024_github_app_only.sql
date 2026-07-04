-- migrate:up

UPDATE git_provider_connections
SET revoked_at = now(), updated_at = now()
WHERE git_provider = 'github'
  AND auth_type = 'pat'
  AND revoked_at IS NULL;

UPDATE repo_integrations ri
SET enabled = false, updated_at = now()
FROM git_provider_connections gpc
WHERE ri.connection_id = gpc.id
  AND gpc.git_provider = 'github'
  AND gpc.auth_type = 'pat';

-- migrate:down

-- Legacy PAT GitHub connections cannot be restored automatically.
