import type { RepoIntegrationCreate } from "@/api/settings-types"
import { GitConnectionRepoPicker } from "@/components/git-connections/GitConnectionRepoPicker"

type ConnectionRepoFlowProps = {
  teamId: string
  gitProvider: string
  authTypeFilter?: "app" | "oauth"
  form: RepoIntegrationCreate
  onFormChange: (next: RepoIntegrationCreate) => void
}

export function ConnectionRepoFlow({
  teamId,
  gitProvider,
  authTypeFilter,
  form,
  onFormChange,
}: ConnectionRepoFlowProps) {
  return (
    <GitConnectionRepoPicker
      teamId={teamId}
      gitProvider={gitProvider}
      authTypeFilter={authTypeFilter}
      connectionId={form.connection_id ?? ""}
      onConnectionChange={(nextConnectionId) =>
        onFormChange({ ...form, connection_id: nextConnectionId })
      }
      repoFullName={form.repo_full_name ?? ""}
      externalRepoId={form.external_repo_id ?? ""}
      onRepoChange={({ fullName, externalRepoId }) =>
        onFormChange({
          ...form,
          repo_full_name: fullName,
          external_repo_id: externalRepoId,
        })
      }
    />
  )
}
