import { useEffect, useMemo } from "react"

import { apiErrorMessage } from "@/api/client"
import type { GitConnection } from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import { Input } from "@/components/ui/input"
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

function connectionLabel(connection: GitConnection): string {
  const provider = connection.git_provider
  if (connection.instance_url) {
    return `${provider} (${connection.instance_url})`
  }
  if (provider === "github") {
    return connection.auth_type === "app" ? "GitHub (App)" : "GitHub (PAT)"
  }
  if (provider === "gitlab") {
    return connection.auth_type === "oauth" ? "GitLab (OAuth)" : "GitLab (PAT)"
  }
  if (provider === "azure-devops") {
    return connection.auth_type === "oauth"
      ? "Azure DevOps (OAuth)"
      : "Azure DevOps (PAT)"
  }
  if (provider === "bitbucket") {
    return connection.auth_type === "oauth"
      ? `Bitbucket (OAuth${connection.instance_url ? ` · ${connection.instance_url}` : ""})`
      : "Bitbucket (App Password)"
  }
  return provider
}

type GitConnectionRepoPickerProps = {
  teamId: string
  gitProvider: string
  authTypeFilter?: "app" | "pat" | "oauth"
  connectionId: string
  onConnectionChange: (connectionId: string) => void
  repoFullName: string
  externalRepoId: string
  onRepoChange: (repo: { fullName: string; externalRepoId: string }) => void
}

export function GitConnectionRepoPicker({
  teamId,
  gitProvider,
  authTypeFilter,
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
          connection.status === "connected" &&
          connection.git_provider === gitProvider &&
          (authTypeFilter ? connection.auth_type === authTypeFilter : true),
      ),
    [authTypeFilter, connections.data?.items, gitProvider],
  )
  const selectedConnection = filteredConnections.find(
    (connection) => connection.id === connectionId,
  )
  const usesGithubPatTextInput =
    gitProvider === "github" && selectedConnection?.auth_type === "pat"
  const repositories = useGitConnectionRepositories(
    teamId,
    usesGithubPatTextInput ? null : connectionId || null,
    "",
  )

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
                  {connectionLabel(connection)}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>

      {!filteredConnections.length ? (
        <p className="text-muted-foreground text-sm">
          {authTypeFilter === "app"
            ? "No GitHub App connection found. Install one under Team → Git Connections, or use Personal access token when adding a repository."
            : authTypeFilter === "oauth"
              ? gitProvider === "azure-devops"
                ? "No Azure DevOps OAuth connection found. Connect one under Team → Git Connections, or use Personal access token when adding a repository."
                : "No GitLab OAuth connection found. Connect one under Team → Git Connections, or use Personal access token when adding a repository."
              : "No active Git connection for this provider. Connect one in the Git Connections tab first."}
        </p>
      ) : null}

      {usesGithubPatTextInput ? (
        <Field label="Repository (owner/repo)">
          <Input
            required
            value={repoFullName}
            onChange={(event) =>
              onRepoChange({
                fullName: event.target.value,
                externalRepoId: "",
              })
            }
            placeholder="acme-corp/backend-api"
            disabled={!connectionId}
          />
        </Field>
      ) : (
        <Field label="Repository">
          {repositories.isError ? (
            <p className="text-destructive text-sm">
              {apiErrorMessage(
                repositories.error,
                "Failed to load repositories for this Git connection.",
              )}
            </p>
          ) : null}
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
      )}
    </div>
  )
}
