import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import type {
  SystemGithubAppUpdate,
  SystemSettings,
  SystemSettingsUpdate,
} from "@/api/system-settings-types"
import { api } from "@/api/client"

export function useSystemSettings() {
  return useQuery({
    queryKey: ["settings", "system"],
    queryFn: () => api<SystemSettings>("/settings/system"),
  })
}

export function useUpdateSystemSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: SystemSettingsUpdate) =>
      api<SystemSettings>("/settings/system", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "system"] })
    },
  })
}

export function useUpdateGithubAppSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: SystemGithubAppUpdate) =>
      api<SystemSettings>("/settings/system/github-app", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "system"] })
    },
  })
}
