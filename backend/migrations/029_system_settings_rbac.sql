-- migrate:up
INSERT INTO rbac_actions (key, display_name) VALUES
  ('settings.system.read', 'Read System Settings'),
  ('settings.system.update', 'Update System Settings')
ON CONFLICT (key) DO NOTHING;

INSERT INTO rbac_role_permissions (role_id, action_id, resource_scope_id, allowed)
SELECT r.id, a.id, s.id, true
FROM rbac_roles r
CROSS JOIN rbac_actions a
CROSS JOIN rbac_resource_scopes s
WHERE r.key = 'org_admin'
  AND a.key IN ('settings.system.read', 'settings.system.update')
ON CONFLICT (role_id, action_id, resource_scope_id) DO NOTHING;

INSERT INTO rbac_role_permissions (role_id, action_id, resource_scope_id, allowed)
SELECT r.id, a.id, s.id, true
FROM rbac_roles r
CROSS JOIN rbac_actions a
CROSS JOIN rbac_resource_scopes s
WHERE r.key = 'org_member'
  AND a.key = 'settings.system.read'
ON CONFLICT (role_id, action_id, resource_scope_id) DO NOTHING;

-- migrate:down
DELETE FROM rbac_role_permissions
WHERE action_id IN (
  SELECT id FROM rbac_actions
  WHERE key IN ('settings.system.read', 'settings.system.update')
);

DELETE FROM rbac_actions
WHERE key IN ('settings.system.read', 'settings.system.update');
