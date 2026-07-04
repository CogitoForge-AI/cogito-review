import { useState } from "react"
import { toast } from "sonner"

import type { GitConnection } from "@/api/settings-types"
import { ConfirmDialog } from "@/components/patterns/confirm-dialog"
import { EmptyState } from "@/components/patterns/empty-state"
import { PaginatedListPanel } from "@/components/patterns/paginated-list-panel"
import {
  TABLE_ACTIONS_CELL_CLASS,
  TABLE_ACTIONS_HEAD_CLASS,
  TableRowActions,
} from "@/components/patterns/table-actions"
import { ProviderLogo } from "@/components/settings/repo-integration/ProviderLogo"
import {
  gitProviderDisplayLabel,
  gitProviderInstanceHint,
  gitProviderLogoId,
} from "@/components/settings/repo-integration/providers"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  useGitConnections,
  useRevokeGitConnection,
} from "@/hooks/use-git-connections"

const AUTH_TYPE_LABELS: Record<string, string> = {
  oauth: "OAuth",
  app: "App",
}

function connectionLabel(connection: GitConnection): string {
  return gitProviderDisplayLabel(
    connection.git_provider,
    connection.git_provider === "gitlab" ? connection.instance_url : "",
  )
}

function connectionInstanceHint(connection: GitConnection): string | null {
  if (connection.git_provider === "gitlab") {
    return gitProviderInstanceHint({
      git_provider: connection.git_provider,
      gitlab_base_url: connection.instance_url,
    })
  }
  if (connection.git_provider === "bitbucket-dc" && connection.instance_url.trim()) {
    return gitProviderInstanceHint({
      git_provider: connection.git_provider,
      bitbucket_dc_base_url: connection.instance_url,
    })
  }
  if (connection.git_provider === "azure-devops" && connection.instance_url.trim()) {
    return connection.instance_url
  }
  if (
    connection.git_provider === "bitbucket" &&
    connection.auth_type === "oauth" &&
    connection.instance_url.trim()
  ) {
    return `workspace: ${connection.instance_url}`
  }
  if (connection.instance_url.trim()) {
    try {
      return new URL(connection.instance_url).host
    } catch {
      return connection.instance_url.replace(/^https?:\/\//, "").replace(/\/$/, "")
    }
  }
  return null
}

function connectionLogoId(connection: GitConnection) {
  return gitProviderLogoId(
    connection.git_provider,
    connection.git_provider === "gitlab" ? connection.instance_url : "",
  )
}

type GitConnectionsPanelProps = {
  teamId: string
  canManage: boolean
}

export function GitConnectionsPanel({
  teamId,
  canManage,
}: GitConnectionsPanelProps) {
  const [page, setPage] = useState(1)
  const connections = useGitConnections(teamId)
  const revokeConnection = useRevokeGitConnection(teamId)
  const [pendingRevoke, setPendingRevoke] = useState<GitConnection | null>(null)

  const actionColSpan = canManage ? 5 : 4

  async function handleRevokeConfirm() {
    if (!pendingRevoke) return
    try {
      const result = await revokeConnection.mutateAsync(pendingRevoke.id)
      toast.success(
        result.linked_repo_count
          ? `Connection revoked (${result.linked_repo_count} linked repositories may stop working)`
          : "Connection revoked",
      )
      setPendingRevoke(null)
    } catch {
      toast.error("Failed to revoke connection")
    }
  }

  return (
    <>
      <PaginatedListPanel
        query={connections}
        page={page}
        onPageChange={setPage}
      >
        {(items) => {
          const visibleItems = items.filter(
            (connection) =>
              connection.auth_type === "app" || connection.auth_type === "oauth",
          )
          return (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Provider</TableHead>
                <TableHead>Auth</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-32 text-right">Linked repos</TableHead>
                {canManage ? (
                  <TableHead className={TABLE_ACTIONS_HEAD_CLASS}>
                    Actions
                  </TableHead>
                ) : null}
              </TableRow>
            </TableHeader>
            <TableBody>
              {visibleItems.length ? (
                visibleItems.map((connection) => {
                  const hint = connectionInstanceHint(connection)
                  return (
                    <TableRow key={connection.id}>
                      <TableCell>
                        <div className="flex items-center gap-2.5">
                          <ProviderLogo
                            providerId={connectionLogoId(connection)}
                            className="size-5"
                          />
                          <div className="min-w-0">
                            <p className="text-sm font-medium">
                              {connectionLabel(connection)}
                            </p>
                            {connection.auth_type === "app" &&
                            connection.external_account_id.trim() ? (
                              <p className="text-muted-foreground truncate text-xs">
                                {connection.external_account_id}
                              </p>
                            ) : hint ? (
                              <p className="text-muted-foreground truncate text-xs">
                                {hint}
                              </p>
                            ) : null}
                          </div>
                        </div>
                      </TableCell>
                      <TableCell>
                        {AUTH_TYPE_LABELS[connection.auth_type] ??
                          connection.auth_type}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            connection.status === "connected"
                              ? "default"
                              : "secondary"
                          }
                        >
                          {connection.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        {connection.linked_repo_count}
                      </TableCell>
                      {canManage ? (
                        <TableCell className={TABLE_ACTIONS_CELL_CLASS}>
                          <TableRowActions>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="text-muted-foreground hover:text-destructive h-8 px-3"
                              onClick={() => setPendingRevoke(connection)}
                            >
                              Revoke
                            </Button>
                          </TableRowActions>
                        </TableCell>
                      ) : null}
                    </TableRow>
                  )
                })
              ) : (
                <EmptyState colSpan={actionColSpan}>
                  {canManage
                    ? 'No Git connections yet. Click "Connect provider" to add one.'
                    : "No Git connections configured for this team yet."}
                </EmptyState>
              )}
            </TableBody>
          </Table>
          )
        }}
      </PaginatedListPanel>

      <ConfirmDialog
        open={pendingRevoke !== null}
        onOpenChange={(open) => {
          if (!open) setPendingRevoke(null)
        }}
        title="Revoke Git connection?"
        description={
          pendingRevoke
            ? `Revoke ${connectionLabel(pendingRevoke)}? ${
                pendingRevoke.linked_repo_count
                  ? `${pendingRevoke.linked_repo_count} repository integration(s) are linked and may stop working until reconnected.`
                  : "No repositories are currently linked."
              }`
            : ""
        }
        confirmLabel="Revoke"
        variant="destructive"
        loading={revokeConnection.isPending}
        onConfirm={handleRevokeConfirm}
      />
    </>
  )
}
