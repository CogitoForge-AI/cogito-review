import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/api/client"
import type {
  GitConnection,
  GitConnectionCreate,
  GitConnectionRevokeResponse,
  RemoteRepositoryItem,
} from "@/api/settings-types"
import { usePaginatedList } from "@/hooks/use-paginated-list"
import type { PaginatedList } from "@/lib/pagination"

export function useGitConnections(teamId: string) {
  return useQuery({
    queryKey: ["teams", teamId, "git-connections"],
    queryFn: () =>
      api<PaginatedList<GitConnection>>(`/teams/${teamId}/git-connections`),
  })
}

export function useCreateGitConnection(teamId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: GitConnectionCreate) =>
      api<GitConnection>(`/teams/${teamId}/git-connections`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["teams", teamId, "git-connections"],
      })
    },
  })
}

export function useRevokeGitConnection(teamId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (connectionId: string) =>
      api<GitConnectionRevokeResponse>(
        `/teams/${teamId}/git-connections/${connectionId}/revoke`,
        { method: "POST" },
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["teams", teamId, "git-connections"],
      })
      queryClient.invalidateQueries({ queryKey: ["teams", teamId, "repos"] })
    },
  })
}

export function useGitConnectionRepositories(
  teamId: string,
  connectionId: string | null,
  search: string,
) {
  const query = search.trim()
  return usePaginatedList<RemoteRepositoryItem>({
    queryKey: [
      "teams",
      teamId,
      "git-connections",
      connectionId,
      "repositories",
      query,
    ],
    path: connectionId
      ? `/teams/${teamId}/git-connections/${connectionId}/repositories`
      : "",
    page: 1,
    pageSize: 50,
    filters: query ? { q: query } : undefined,
    enabled: Boolean(connectionId),
  })
}
