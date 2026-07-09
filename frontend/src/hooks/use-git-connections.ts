import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/api/client"
import type {
  GitConnection,
  GitConnectionRevokeResponse,
  GitProviderCapabilitiesListResponse,
  GitHubAppInstallUrl,
  GitHubAppStatus,
  GitHubOAuthAuthorizeRequest,
  GitHubOAuthAuthorizeUrl,
  GitHubOAuthRedirectUri,
  GitLabOAuthAuthorizeRequest,
  GitLabOAuthAuthorizeUrl,
  GitLabOAuthRedirectUri,
  GitLabWebhookProvisionStatus,
  AdoOAuthAuthorizeRequest,
  AdoOAuthAuthorizeUrl,
  AdoOAuthRedirectUri,
  AdoWebhookProvisionStatus,
  BitbucketOAuthAuthorizeRequest,
  BitbucketOAuthAuthorizeUrl,
  BitbucketOAuthRedirectUri,
  BitbucketWebhookProvisionStatus,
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

export function useGitProviderCapabilities() {
  return useQuery({
    queryKey: ["git-providers", "capabilities"],
    queryFn: () =>
      api<GitProviderCapabilitiesListResponse>("/git-providers/capabilities"),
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

export function useGithubAppStatus() {
  return useQuery({
    queryKey: ["github-app", "status"],
    queryFn: () => api<GitHubAppStatus>("/github/app/status"),
  })
}

export function useGithubAppInstallUrl(teamId: string) {
  return useMutation({
    mutationFn: () =>
      api<GitHubAppInstallUrl>(`/teams/${teamId}/git-connections/github/install-url`),
  })
}

export function useGithubOAuthRedirectUri() {
  return useQuery({
    queryKey: ["github-oauth", "redirect-uri"],
    queryFn: () => api<GitHubOAuthRedirectUri>("/github/oauth/redirect-uri"),
  })
}

export function useGithubOAuthAuthorizeUrl(teamId: string) {
  return useMutation({
    mutationFn: (payload: GitHubOAuthAuthorizeRequest) =>
      api<GitHubOAuthAuthorizeUrl>(
        `/teams/${teamId}/git-connections/github/oauth/authorize-url`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
  })
}

export function useGithubAppFinishInstall(teamId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<GitConnection>(`/teams/${teamId}/git-connections/github/finish-install`, {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["teams", teamId, "git-connections"],
      })
    },
  })
}

export const githubAppInstallPendingKey = (teamId: string) =>
  `github-app-install-pending:${teamId}`

export const githubOAuthPendingKey = (teamId: string) =>
  `github-oauth-pending:${teamId}`

export const gitlabOAuthPendingKey = (teamId: string) =>
  `gitlab-oauth-pending:${teamId}`

export const adoOAuthPendingKey = (teamId: string) =>
  `ado-oauth-pending:${teamId}`

export const bitbucketOAuthPendingKey = (teamId: string) =>
  `bitbucket-oauth-pending:${teamId}`

export function useGitlabOAuthRedirectUri() {
  return useQuery({
    queryKey: ["gitlab-oauth", "redirect-uri"],
    queryFn: () => api<GitLabOAuthRedirectUri>("/gitlab/oauth/redirect-uri"),
  })
}

export function useGitlabWebhookProvisionStatus() {
  return useQuery({
    queryKey: ["gitlab-oauth", "webhook-provision-status"],
    queryFn: () =>
      api<GitLabWebhookProvisionStatus>("/gitlab/oauth/webhook-provision-status"),
  })
}

export function useGitlabOAuthAuthorizeUrl(teamId: string) {
  return useMutation({
    mutationFn: (payload: GitLabOAuthAuthorizeRequest) =>
      api<GitLabOAuthAuthorizeUrl>(
        `/teams/${teamId}/git-connections/gitlab/oauth/authorize-url`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
  })
}

export function useAdoOAuthRedirectUri() {
  return useQuery({
    queryKey: ["ado-oauth", "redirect-uri"],
    queryFn: () => api<AdoOAuthRedirectUri>("/ado/oauth/redirect-uri"),
  })
}

export function useAdoWebhookProvisionStatus() {
  return useQuery({
    queryKey: ["ado-oauth", "webhook-provision-status"],
    queryFn: () =>
      api<AdoWebhookProvisionStatus>("/ado/oauth/webhook-provision-status"),
  })
}

export function useAdoOAuthAuthorizeUrl(teamId: string) {
  return useMutation({
    mutationFn: (payload: AdoOAuthAuthorizeRequest) =>
      api<AdoOAuthAuthorizeUrl>(
        `/teams/${teamId}/git-connections/ado/oauth/authorize-url`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
  })
}

export function useBitbucketOAuthRedirectUri() {
  return useQuery({
    queryKey: ["bitbucket-oauth", "redirect-uri"],
    queryFn: () => api<BitbucketOAuthRedirectUri>("/bitbucket/oauth/redirect-uri"),
  })
}

export function useBitbucketWebhookProvisionStatus() {
  return useQuery({
    queryKey: ["bitbucket-oauth", "webhook-provision-status"],
    queryFn: () =>
      api<BitbucketWebhookProvisionStatus>(
        "/bitbucket/oauth/webhook-provision-status",
      ),
  })
}

export function useBitbucketOAuthAuthorizeUrl(teamId: string) {
  return useMutation({
    mutationFn: (payload: BitbucketOAuthAuthorizeRequest) =>
      api<BitbucketOAuthAuthorizeUrl>(
        `/teams/${teamId}/git-connections/bitbucket/oauth/authorize-url`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
  })
}
