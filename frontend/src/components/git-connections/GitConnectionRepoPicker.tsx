import { useEffect, useMemo } from "react"

import type { GitConnection } from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  useGitConnectionRepositories,
  useGitConnections,
} from "@/hooks/use-git-connections"

type GitConnectionRepoPickerProps = {
  teamId: string
  gitProvider: string
  connectionId: string
  onConnectionChange: (connectionId: string) => void
  repoFullName: string
  externalRepoId: string
  onRepoChange: (repo: { fullName: string; externalRepoId: string }) => void
}

export function GitConnectionRepoPicker({
  teamId,
  gitProvider,
  connectionId,
  onConnectionChange,
  repoFullName,
  externalRepoId,
  onRepoChange,
}: GitConnectionRepoPickerProps) {
  const connections = useGitConnections(teamId)
  const filteredConnections = useMemo(
    () =>
      (connections.data?.items ?? []).filter(
        (connection: GitConnection) =>
          connection.status === "connected" && connection.git_provider === gitProvider,
      ),
    [connections.data?.items, gitProvider],
  )
  const repositories = useGitConnectionRepositories(teamId, connectionId || null, "")

  useEffect(() => {
    if (connectionId || filteredConnections.length !== 1) return
    onConnectionChange(filteredConnections[0].id)
  }, [connectionId, filteredConnections, onConnectionChange])

  return (
    <div className="flex flex-col gap-3">
      <Field label="Git connection">
        <Select value={connectionId} onValueChange={onConnectionChange}>
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Select a team Git connection" />
          </SelectTrigger>
          <SelectContent position="popper">
            <SelectGroup>
              {filteredConnections.map((connection) => (
                <SelectItem key={connection.id} value={connection.id}>
                  {connection.instance_url
                    ? `${connection.git_provider} (${connection.instance_url})`
                    : connection.git_provider}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>

      {!filteredConnections.length ? (
        <p className="text-muted-foreground text-sm">
          No active Git connection for this provider. Connect one in the Git Connections
          tab first.
        </p>
      ) : null}

      <Field label="Repository">
        <Select
          value={externalRepoId || repoFullName || undefined}
          onValueChange={(value) => {
            const selected = repositories.data?.items.find(
              (item) => item.id === value || item.full_name === value,
            )
            if (!selected) return
            onRepoChange({
              fullName: selected.full_name,
              externalRepoId: selected.id,
            })
          }}
          disabled={!connectionId}
        >
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Pick a repository" />
          </SelectTrigger>
          <SelectContent position="popper">
            <SelectGroup>
              {(repositories.data?.items ?? []).map((item) => (
                <SelectItem key={item.id} value={item.id}>
                  {item.full_name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
    </div>
  )
}
