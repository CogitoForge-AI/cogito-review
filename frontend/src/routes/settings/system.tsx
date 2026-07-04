import { createFileRoute } from "@tanstack/react-router"

import { AppShell } from "@/components/layout/AppShell"
import { DataPanel } from "@/components/patterns/data-panel"
import { SystemSettingsEditor } from "@/components/settings/system/SystemSettingsEditor"
import { useMe } from "@/hooks/use-auth"
import { useSystemSettings } from "@/hooks/use-system-settings"
import { hasOrgPermission, requireOrgPermission } from "@/lib/permissions"

export const Route = createFileRoute("/settings/system")({
  beforeLoad: requireOrgPermission("settings.system.read"),
  component: SystemSettingsPage,
})

function SystemSettingsPage() {
  const settings = useSystemSettings()
  const me = useMe()
  const canUpdate = hasOrgPermission(me.data, "settings.system.update")

  return (
    <AppShell
      title="System"
      description="Organization-wide URLs, review runtime, analytics, and deployment settings."
    >
      <DataPanel loading={settings.isPending} error={settings.isError}>
        {settings.data ? (
          <SystemSettingsEditor data={settings.data} canUpdate={canUpdate} />
        ) : null}
      </DataPanel>
    </AppShell>
  )
}
