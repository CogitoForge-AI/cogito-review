import { Lock, Radio, Server } from "lucide-react"

import type { SystemSettingsInfrastructure } from "@/api/system-settings-types"
import { Badge } from "@/components/ui/badge"
import {
  ReadonlyValue,
  SettingsFieldGrid,
  SystemSectionCard,
} from "@/components/settings/system/SystemSectionCard"

export function InfrastructurePanel({
  infrastructure,
}: {
  infrastructure: SystemSettingsInfrastructure
}) {
  return (
    <div className="flex flex-col gap-4">
      <SystemSectionCard
        icon={Server}
        title="Runtime"
        description="Deployment topology values from environment. Change these in your compose, Helm, or Kubernetes manifests."
      >
        <SettingsFieldGrid>
          <ReadonlyValue
            label="Runtime provider"
            value={infrastructure.runtime_provider}
          />
          <ReadonlyValue
            label="Workspace root"
            value={infrastructure.workspace_root}
          />
          <ReadonlyValue
            label="Docker host"
            value={infrastructure.docker_host || "Auto"}
          />
          <ReadonlyValue
            label="Agent network"
            value={infrastructure.agent_network || "Default"}
          />
          <ReadonlyValue
            label="K8s namespace"
            value={infrastructure.k8s_namespace || "—"}
          />
          <ReadonlyValue
            label="K8s run namespace"
            value={infrastructure.k8s_run_namespace || "—"}
          />
        </SettingsFieldGrid>
      </SystemSectionCard>

      <SystemSectionCard
        icon={Lock}
        title="Auth bootstrap"
        description="Initial authentication and bootstrap configuration from environment."
      >
        <SettingsFieldGrid>
          <div className="flex flex-col gap-1.5">
            <span className="text-muted-foreground text-xs font-medium">
              Auth enabled
            </span>
            <Badge variant={infrastructure.auth_enabled ? "default" : "secondary"}>
              {infrastructure.auth_enabled ? "Enabled" : "Disabled"}
            </Badge>
          </div>
          <ReadonlyValue
            label="Bootstrap org admin email"
            value={infrastructure.bootstrap_org_admin_email || "Not set"}
          />
        </SettingsFieldGrid>
      </SystemSectionCard>

      <SystemSectionCard
        icon={Radio}
        title="Observability & app shell"
        description="Metrics binding and static assets served by the API process."
      >
        <SettingsFieldGrid>
          <div className="flex flex-col gap-1.5">
            <span className="text-muted-foreground text-xs font-medium">
              Metrics
            </span>
            <Badge variant={infrastructure.metrics_enabled ? "default" : "secondary"}>
              {infrastructure.metrics_enabled ? "Enabled" : "Disabled"}
            </Badge>
          </div>
          <ReadonlyValue
            label="Metrics bind"
            value={`${infrastructure.metrics_bind_host}:${infrastructure.metrics_bind_port}`}
          />
          <ReadonlyValue label="Static dir" value={infrastructure.static_dir} />
          <ReadonlyValue label="App version" value={infrastructure.app_version} />
        </SettingsFieldGrid>
      </SystemSectionCard>
    </div>
  )
}
