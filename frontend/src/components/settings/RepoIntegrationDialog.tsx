import { ArrowLeft, Copy } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { apiBaseUrl, apiErrorMessage } from "@/api/client"
import type {
  RepoIntegration,
  RepoIntegrationCreate,
  RepoIntegrationUpdate,
} from "@/api/settings-types"
import { GitConnectionRepoPicker } from "@/components/git-connections/GitConnectionRepoPicker"
import { Field } from "@/components/forms/Field"
import { ConfirmDialog } from "@/components/patterns/confirm-dialog"
import { ProviderPicker } from "@/components/settings/repo-integration/ProviderPicker"
import {
  getGitProvider,
  getGitProviderForStoredValue,
  GIT_PROVIDER_OPTIONS,
  GITLAB_CLOUD_BASE_URL,
  isGitLabCloudUrl,
  repoFormFromGitProvider,
  type GitProviderDefinition,
  type GitProviderPickerId,
} from "@/components/settings/repo-integration/providers"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import {
  useCreateGitConnection,
  useGitConnections,
} from "@/hooks/use-git-connections"
import {
  useCreateRepoIntegration,
  useDeleteRepoIntegration,
  useLlmProviders,
  useUpdateRepoIntegration,
} from "@/hooks/use-settings"
import { emptyRepoForm } from "@/lib/settings-constants"
import { cn } from "@/lib/utils"

type RepoIntegrationDialogProps = {
  teamId: string
  open: boolean
  onOpenChange: (open: boolean) => void
  repo?: RepoIntegration | null
  sessionKey: number
  onDeleted?: () => void
}

function repoFormFromIntegration(
  repo: RepoIntegration | null | undefined,
): RepoIntegrationCreate {
  if (!repo) return emptyRepoForm()
  return {
    connection_id: repo.connection_id,
    external_repo_id: repo.external_repo_id,
    name: repo.name,
    git_provider: repo.git_provider,
    repo_full_name: repo.repo_full_name,
    llm_provider_id: repo.llm_provider_id,
  }
}

function deriveRepoName(repoFullName: string): string {
  const segment = repoFullName.split("/").filter(Boolean).at(-1)
  return segment ?? repoFullName
}

function gitProviderSelectValue(
  gitProvider: string,
  gitlabBaseUrl: string,
): string {
  if (gitProvider === "gitlab") {
    return isGitLabCloudUrl(gitlabBaseUrl) ? "gitlab" : "gitlab-self-hosted"
  }
  return gitProvider
}

function connectionLabel(
  gitProvider: string,
  instanceUrl: string,
): string {
  return instanceUrl ? `${gitProvider} (${instanceUrl})` : gitProvider
}

function RepoIntegrationForm({
  teamId,
  repo,
  preset,
  onOpenChange,
  onBack,
  onDeleted,
}: {
  teamId: string
  repo?: RepoIntegration | null
  preset?: GitProviderDefinition
  onOpenChange: (open: boolean) => void
  onBack?: () => void
  onDeleted?: () => void
}) {
  const isEdit = Boolean(repo)
  const hideProviderSelect = !isEdit && Boolean(preset)
  const hideDisplayName = hideProviderSelect
  const llmProviders = useLlmProviders()
  const gitConnections = useGitConnections(teamId)
  const createGitConnection = useCreateGitConnection(teamId)
  const createRepo = useCreateRepoIntegration(teamId)
  const updateRepo = useUpdateRepoIntegration(teamId)
  const deleteRepo = useDeleteRepoIntegration(teamId)
  const enabledLlmProviders = (llmProviders.data?.items ?? []).filter(
    (provider) => provider.enabled,
  )

  const [form, setForm] = useState(() =>
    preset ? repoFormFromGitProvider(preset) : repoFormFromIntegration(repo),
  )
  const [llmProviderId, setLlmProviderId] = useState(
    () => repo?.llm_provider_id ?? "__default__",
  )
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false)
  const [webhookSecret, setWebhookSecret] = useState("")
  const [adoWebhookUsername, setAdoWebhookUsername] = useState("")
  const [adoWebhookPassword, setAdoWebhookPassword] = useState("")
  const [gitlabWebhookSecret, setGitlabWebhookSecret] = useState("")
  const [bitbucketWebhookSecret, setBitbucketWebhookSecret] = useState("")
  const [bitbucketDcWebhookUsername, setBitbucketDcWebhookUsername] = useState("")
  const [bitbucketDcWebhookPassword, setBitbucketDcWebhookPassword] = useState("")
  const [systemPrompt, setSystemPrompt] = useState(() => repo?.system_prompt ?? "")
  const [githubConnectMethod, setGithubConnectMethod] = useState<"app" | "pat">("pat")
  const [githubPat, setGithubPat] = useState("")
  const [gitlabConnectMethod, setGitlabConnectMethod] = useState<"oauth" | "pat">(
    "oauth",
  )
  const [gitlabPat, setGitlabPat] = useState("")
  const [gitlabPatInstanceUrl, setGitlabPatInstanceUrl] = useState(
    () => preset?.gitlabBaseUrlDefault ?? GITLAB_CLOUD_BASE_URL,
  )
  const [adoConnectMethod, setAdoConnectMethod] = useState<"oauth" | "pat">("oauth")
  const [adoPat, setAdoPat] = useState("")
  const [adoPatOrganization, setAdoPatOrganization] = useState("")
  const [bitbucketConnectMethod, setBitbucketConnectMethod] = useState<"oauth" | "pat">(
    "oauth",
  )
  const [bitbucketPat, setBitbucketPat] = useState("")
  const [bitbucketDcPat, setBitbucketDcPat] = useState("")
  const [bitbucketDcInstanceUrl, setBitbucketDcInstanceUrl] = useState("")

  const editPreset =
    isEdit && repo
      ? getGitProviderForStoredValue(repo.git_provider, repo.gitlab_base_url)
      : undefined
  const displayPreset = preset ?? editPreset
  const isAzureDevOps = form.git_provider === "azure-devops"
  const isGitLab = form.git_provider === "gitlab"
  const isBitbucket = form.git_provider === "bitbucket"
  const isBitbucketDc = form.git_provider === "bitbucket-dc"
  const isGitLabSelfHosted =
    isGitLab &&
    (displayPreset?.requireGitlabBaseUrl === true ||
      !isGitLabCloudUrl(repo?.gitlab_base_url ?? ""))
  const isGitHub = !isAzureDevOps && !isGitLab && !isBitbucket && !isBitbucketDc

  const currentConnection = (gitConnections.data?.items ?? []).find(
    (connection) => connection.id === (repo?.connection_id ?? form.connection_id),
  )
  const existingGithubPatConnection = (gitConnections.data?.items ?? []).find(
    (connection) =>
      connection.git_provider === "github" &&
      connection.auth_type === "pat" &&
      connection.status === "connected",
  )
  const normalizedGitlabPatInstanceUrl = isGitLabSelfHosted
    ? gitlabPatInstanceUrl.trim().replace(/\/$/, "")
    : ""
  const existingGitlabPatConnection = (gitConnections.data?.items ?? []).find(
    (connection) => {
      if (
        connection.git_provider !== "gitlab" ||
        connection.auth_type !== "pat" ||
        connection.status !== "connected"
      ) {
        return false
      }
      if (isGitLabSelfHosted) {
        return connection.instance_url === normalizedGitlabPatInstanceUrl
      }
      return isGitLabCloudUrl(connection.instance_url)
    },
  )
  const normalizedAdoPatOrganization = adoPatOrganization.trim().toLowerCase()
  const existingAdoPatConnection = (gitConnections.data?.items ?? []).find(
    (connection) => {
      if (
        connection.git_provider !== "azure-devops" ||
        connection.auth_type !== "pat" ||
        connection.status !== "connected"
      ) {
        return false
      }
      if (!normalizedAdoPatOrganization) {
        return !connection.instance_url
      }
      return connection.instance_url === normalizedAdoPatOrganization
    },
  )
  const existingBitbucketPatConnection = (gitConnections.data?.items ?? []).find(
    (connection) =>
      connection.git_provider === "bitbucket" &&
      connection.auth_type === "pat" &&
      connection.status === "connected",
  )
  const usesGithubPatCreate = !isEdit && isGitHub && githubConnectMethod === "pat"
  const usesGitlabPatCreate = !isEdit && isGitLab && gitlabConnectMethod === "pat"
  const usesAdoPatCreate = !isEdit && isAzureDevOps && adoConnectMethod === "pat"
  const usesBitbucketPatCreate = !isEdit && isBitbucket && bitbucketConnectMethod === "pat"
  const usesBitbucketDcPatCreate = !isEdit && isBitbucketDc
  const normalizedBitbucketDcInstanceUrl = bitbucketDcInstanceUrl.trim().replace(/\/$/, "")
  const usesGithubAppWebhook =
    isGitHub &&
    !usesGithubPatCreate &&
    (currentConnection?.auth_type === "app" ||
      (!currentConnection && githubConnectMethod === "app"))
  const usesGitlabOAuthAutoWebhook =
    isGitLab && !isEdit && !usesGitlabPatCreate && gitlabConnectMethod === "oauth"
  const usesAdoOAuthAutoWebhook =
    isAzureDevOps && !isEdit && !usesAdoPatCreate && adoConnectMethod === "oauth"
  const usesBitbucketOAuthAutoWebhook =
    isBitbucket && !isEdit && !usesBitbucketPatCreate && bitbucketConnectMethod === "oauth"

  const isPending =
    createRepo.isPending ||
    updateRepo.isPending ||
    deleteRepo.isPending ||
    createGitConnection.isPending

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    const repoFullName = form.repo_full_name?.trim() ?? ""
    let connectionId = form.connection_id

    if (!isEdit) {
      if (usesGithubPatCreate) {
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!webhookSecret.trim()) {
          toast.error("Enter a webhook secret")
          return
        }
        if (existingGithubPatConnection) {
          connectionId = existingGithubPatConnection.id
        } else {
          if (!githubPat.trim()) {
            toast.error("Enter a personal access token")
            return
          }
          try {
            const connection = await createGitConnection.mutateAsync({
              git_provider: "github",
              auth_type: "pat",
              token: githubPat.trim(),
              repo_full_name: repoFullName,
            })
            connectionId = connection.id
          } catch (error) {
            toast.error(apiErrorMessage(error, "Failed to connect GitHub PAT"))
            return
          }
        }
      } else if (usesGitlabPatCreate) {
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!gitlabWebhookSecret.trim()) {
          toast.error("Enter a webhook signing token")
          return
        }
        if (isGitLabSelfHosted && !normalizedGitlabPatInstanceUrl) {
          toast.error("Enter a GitLab instance URL")
          return
        }
        if (existingGitlabPatConnection) {
          connectionId = existingGitlabPatConnection.id
        } else {
          if (!gitlabPat.trim()) {
            toast.error("Enter a personal access token")
            return
          }
          try {
            const connection = await createGitConnection.mutateAsync({
              git_provider: "gitlab",
              auth_type: "pat",
              token: gitlabPat.trim(),
              instance_url: normalizedGitlabPatInstanceUrl,
            })
            connectionId = connection.id
          } catch (error) {
            toast.error(apiErrorMessage(error, "Failed to connect GitLab PAT"))
            return
          }
        }
      } else if (usesAdoPatCreate) {
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!normalizedAdoPatOrganization) {
          toast.error("Enter an Azure DevOps organization")
          return
        }
        if (!adoWebhookUsername.trim() || !adoWebhookPassword.trim()) {
          toast.error("Enter webhook username and password")
          return
        }
        if (existingAdoPatConnection) {
          connectionId = existingAdoPatConnection.id
        } else {
          if (!adoPat.trim()) {
            toast.error("Enter a personal access token")
            return
          }
          try {
            const connection = await createGitConnection.mutateAsync({
              git_provider: "azure-devops",
              auth_type: "pat",
              token: adoPat.trim(),
              instance_url: normalizedAdoPatOrganization,
            })
            connectionId = connection.id
          } catch (error) {
            toast.error(apiErrorMessage(error, "Failed to connect Azure DevOps PAT"))
            return
          }
        }
      } else if (usesBitbucketPatCreate) {
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!bitbucketWebhookSecret.trim()) {
          toast.error("Enter a webhook secret")
          return
        }
        if (existingBitbucketPatConnection) {
          connectionId = existingBitbucketPatConnection.id
        } else {
          if (!bitbucketPat.trim()) {
            toast.error("Enter an App Password")
            return
          }
          try {
            const connection = await createGitConnection.mutateAsync({
              git_provider: "bitbucket",
              auth_type: "pat",
              token: bitbucketPat.trim(),
            })
            connectionId = connection.id
          } catch (error) {
            toast.error(apiErrorMessage(error, "Failed to connect Bitbucket App Password"))
            return
          }
        }
      } else if (usesBitbucketDcPatCreate) {
        if (!normalizedBitbucketDcInstanceUrl) {
          toast.error("Enter a Bitbucket Data Center URL")
          return
        }
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!bitbucketDcPat.trim()) {
          toast.error("Enter an HTTP access token")
          return
        }
        if (
          !bitbucketDcWebhookUsername.trim() ||
          !bitbucketDcWebhookPassword.trim()
        ) {
          toast.error("Enter webhook username and password")
          return
        }
        try {
          const connection = await createGitConnection.mutateAsync({
            git_provider: "bitbucket-dc",
            auth_type: "pat",
            token: bitbucketDcPat.trim(),
            instance_url: normalizedBitbucketDcInstanceUrl,
          })
          connectionId = connection.id
        } catch (error) {
          toast.error(
            apiErrorMessage(error, "Failed to connect Bitbucket Data Center"),
          )
          return
        }
      } else if (!connectionId) {
        toast.error("Select a Git connection first")
        return
      }

      if (!repoFullName) {
        toast.error(
          usesGithubPatCreate ||
          usesGitlabPatCreate ||
          usesAdoPatCreate ||
          usesBitbucketPatCreate ||
          usesBitbucketDcPatCreate
            ? "Enter a repository"
            : "Select a repository",
        )
        return
      }
      if (
        isGitLab &&
        !usesGitlabPatCreate &&
        currentConnection?.auth_type === "pat" &&
        !gitlabWebhookSecret.trim()
      ) {
        toast.error("Enter a webhook signing token")
        return
      }
    }
    try {
      if (isEdit && repo) {
        const payload: RepoIntegrationUpdate = {
          name: form.name,
          git_provider: form.git_provider,
          repo_full_name: repoFullName,
          system_prompt: systemPrompt,
          clear_llm_provider_id: llmProviderId === "__default__",
        }
        if (llmProviderId !== "__default__") {
          payload.llm_provider_id = llmProviderId
        }
        if (isAzureDevOps) {
          if (adoWebhookUsername) {
            payload.ado_webhook_username = adoWebhookUsername
          }
          if (adoWebhookPassword) payload.ado_webhook_password = adoWebhookPassword
        } else if (isGitLab) {
          if (gitlabWebhookSecret) {
            payload.gitlab_webhook_secret = gitlabWebhookSecret
          }
        } else if (isBitbucket) {
          if (bitbucketWebhookSecret) {
            payload.bitbucket_webhook_secret = bitbucketWebhookSecret
          }
        } else if (isBitbucketDc) {
          if (bitbucketDcWebhookUsername) {
            payload.bitbucket_dc_webhook_username = bitbucketDcWebhookUsername
          }
          if (bitbucketDcWebhookPassword) {
            payload.bitbucket_dc_webhook_password = bitbucketDcWebhookPassword
          }
        } else if (!usesGithubAppWebhook) {
          if (webhookSecret) payload.github_webhook_secret = webhookSecret
        }
        await updateRepo.mutateAsync({ id: repo.id, payload })
        toast.success("Repository updated")
      } else {
        const payload: RepoIntegrationCreate = {
          connection_id: connectionId,
          external_repo_id: form.external_repo_id,
          name: form.name?.trim() || deriveRepoName(repoFullName),
          git_provider: form.git_provider,
          repo_full_name: repoFullName,
          system_prompt: systemPrompt,
          enabled: true,
          llm_provider_id:
            llmProviderId === "__default__" ? null : llmProviderId,
        }
        if (isAzureDevOps && !usesAdoOAuthAutoWebhook) {
          payload.ado_webhook_username = adoWebhookUsername
          payload.ado_webhook_password = adoWebhookPassword
        } else if (isGitLab && !usesGitlabOAuthAutoWebhook) {
          payload.gitlab_webhook_secret = gitlabWebhookSecret
        } else if (isBitbucket && !usesBitbucketOAuthAutoWebhook) {
          payload.bitbucket_webhook_secret = bitbucketWebhookSecret
        } else if (isBitbucketDc) {
          payload.bitbucket_dc_base_url = normalizedBitbucketDcInstanceUrl
          payload.bitbucket_dc_webhook_username = bitbucketDcWebhookUsername
          payload.bitbucket_dc_webhook_password = bitbucketDcWebhookPassword
        } else if (!usesGithubAppWebhook) {
          payload.github_webhook_secret = webhookSecret
        }
        await createRepo.mutateAsync(payload)
        toast.success("Repository created")
      }
      onOpenChange(false)
    } catch (error) {
      toast.error(
        apiErrorMessage(
          error,
          isEdit ? "Failed to update repository" : "Failed to create repository",
        ),
      )
    }
  }

  async function confirmDelete() {
    if (!repo) return
    try {
      await deleteRepo.mutateAsync(repo.id)
      toast.success("Repository deleted")
      setDeleteConfirmOpen(false)
      onOpenChange(false)
      onDeleted?.()
    } catch {
      toast.error("Failed to delete repository")
    }
  }

  const formTitle = isEdit
    ? "Edit repository"
    : preset
      ? `Configure ${preset.label}`
      : "Add repository"

  const formDescription = isEdit
    ? "Git connection, webhooks, LLM provider, and review prompt for this repository."
    : preset
      ? preset.description
      : "Connect a repository for automated code reviews."

  const repoLabel =
    displayPreset?.repoLabel ??
    (isAzureDevOps
      ? "Repository (org/project/repo)"
      : isGitLab
        ? "Repository (group/project)"
        : isBitbucket
          ? "Repository (workspace/repo)"
          : isBitbucketDc
            ? "Repository (projectKey/repoSlug)"
            : "Repository (owner/repo)")

  const repoPlaceholder =
    displayPreset?.repoPlaceholder ??
    (isAzureDevOps
      ? "contoso/engineering/web-app"
      : isGitLab
        ? "acme-corp/backend-api"
        : isBitbucket
          ? "acme-corp/backend-api"
          : isBitbucketDc
            ? "ACME/backend-api"
            : "acme-corp/backend-api")

  const webhookUrl =
    isEdit && repo?.webhook_url
      ? `${apiBaseUrl()}${repo.webhook_url}`
      : null

  return (
    <>
      <ConfirmDialog
        open={deleteConfirmOpen}
        onOpenChange={setDeleteConfirmOpen}
        title="Delete repository?"
        description={`Delete repository "${repo?.repo_full_name || "All repositories"}"? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        loading={deleteRepo.isPending}
        onConfirm={confirmDelete}
      />
      <DialogHeader className="shrink-0 border-b px-6 py-4">
        <DialogTitle>{formTitle}</DialogTitle>
        <DialogDescription>{formDescription}</DialogDescription>
      </DialogHeader>

      <form className="flex min-h-0 flex-1 flex-col" onSubmit={handleSubmit}>
        <div className="flex flex-col gap-3 overflow-y-auto px-6 py-4">
          {!hideDisplayName ? (
            <Field label="Display name">
              <Input
                value={form.name ?? ""}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </Field>
          ) : null}

          {!hideProviderSelect ? (
            <Field label="Git provider">
              <Select
                value={gitProviderSelectValue(
                  form.git_provider ?? "github",
                  repo?.gitlab_base_url ?? "",
                )}
                onValueChange={(value) => {
                  if (value === "gitlab") {
                    setForm({ ...form, git_provider: "gitlab" })
                    return
                  }
                  if (value === "gitlab-self-hosted") {
                    setForm({ ...form, git_provider: "gitlab" })
                    return
                  }
                  setForm({ ...form, git_provider: value })
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Select git provider" />
                </SelectTrigger>
                <SelectContent position="popper">
                  <SelectGroup>
                    {GIT_PROVIDER_OPTIONS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          ) : null}

          {isEdit ? (
            <>
              <Field label="Git connection">
                <Input
                  readOnly
                  value={
                    currentConnection
                      ? connectionLabel(
                          currentConnection.git_provider,
                          currentConnection.instance_url,
                        )
                      : repo?.connection_id ?? ""
                  }
                  className="bg-muted"
                />
              </Field>
              {repo?.connection_status ? (
                <p className="text-muted-foreground text-sm">
                  Connection status: {repo.connection_status}
                </p>
              ) : null}
              <Field label={repoLabel}>
                <Input
                  required
                  value={form.repo_full_name ?? ""}
                  onChange={(e) =>
                    setForm({ ...form, repo_full_name: e.target.value })
                  }
                  placeholder={repoPlaceholder}
                />
              </Field>
            </>
          ) : (
            <>
              {!isEdit && isGitHub ? (
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={githubConnectMethod === "pat" ? "default" : "outline"}
                    onClick={() => setGithubConnectMethod("pat")}
                  >
                    Personal access token
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={githubConnectMethod === "app" ? "default" : "outline"}
                    onClick={() => setGithubConnectMethod("app")}
                  >
                    GitHub App
                  </Button>
                </div>
              ) : null}

              {!isEdit && isGitLab ? (
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={gitlabConnectMethod === "oauth" ? "default" : "outline"}
                    onClick={() => setGitlabConnectMethod("oauth")}
                  >
                    GitLab OAuth
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={gitlabConnectMethod === "pat" ? "default" : "outline"}
                    onClick={() => setGitlabConnectMethod("pat")}
                  >
                    Personal access token
                  </Button>
                </div>
              ) : null}

              {!isEdit && isAzureDevOps ? (
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={adoConnectMethod === "oauth" ? "default" : "outline"}
                    onClick={() => setAdoConnectMethod("oauth")}
                  >
                    Azure DevOps OAuth
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={adoConnectMethod === "pat" ? "default" : "outline"}
                    onClick={() => setAdoConnectMethod("pat")}
                  >
                    Personal access token
                  </Button>
                </div>
              ) : null}

              {!isEdit && isBitbucket ? (
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={bitbucketConnectMethod === "oauth" ? "default" : "outline"}
                    onClick={() => setBitbucketConnectMethod("oauth")}
                  >
                    Bitbucket OAuth
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={bitbucketConnectMethod === "pat" ? "default" : "outline"}
                    onClick={() => setBitbucketConnectMethod("pat")}
                  >
                    App Password
                  </Button>
                </div>
              ) : null}

              {usesGithubPatCreate ? (
                <>
                  <Field label={repoLabel}>
                    <Input
                      required
                      value={form.repo_full_name ?? ""}
                      onChange={(e) =>
                        setForm({ ...form, repo_full_name: e.target.value })
                      }
                      placeholder={repoPlaceholder}
                    />
                  </Field>
                  <Field label="Access token">
                    <Input
                      type="password"
                      required={!existingGithubPatConnection}
                      autoComplete="off"
                      value={githubPat}
                      onChange={(e) => setGithubPat(e.target.value)}
                      placeholder="ghp_..."
                    />
                    {existingGithubPatConnection ? (
                      <p className="text-muted-foreground text-xs">
                        Leave blank to use the existing GitHub PAT team connection.
                      </p>
                    ) : null}
                  </Field>
                </>
              ) : usesGitlabPatCreate ? (
                <>
                  {isGitLabSelfHosted ? (
                    <Field label="GitLab instance URL">
                      <Input
                        required
                        value={gitlabPatInstanceUrl}
                        onChange={(e) => setGitlabPatInstanceUrl(e.target.value)}
                        placeholder="http://gitlab.internal or https://gitlab.example.com"
                      />
                    </Field>
                  ) : (
                    <Field label="GitLab instance">
                      <Input readOnly value={GITLAB_CLOUD_BASE_URL} className="bg-muted" />
                    </Field>
                  )}
                  <Field label={repoLabel}>
                    <Input
                      required
                      value={form.repo_full_name ?? ""}
                      onChange={(e) =>
                        setForm({ ...form, repo_full_name: e.target.value })
                      }
                      placeholder={repoPlaceholder}
                    />
                  </Field>
                  <Field label="Personal access token">
                    <Input
                      type="password"
                      required={!existingGitlabPatConnection}
                      autoComplete="off"
                      value={gitlabPat}
                      onChange={(e) => setGitlabPat(e.target.value)}
                      placeholder="glpat-..."
                    />
                    {existingGitlabPatConnection ? (
                      <p className="text-muted-foreground text-xs">
                        Leave blank to use the existing GitLab PAT team connection
                        {isGitLabSelfHosted && existingGitlabPatConnection.instance_url
                          ? ` for ${existingGitlabPatConnection.instance_url}`
                          : ""}
                        .
                      </p>
                    ) : null}
                  </Field>
                </>
              ) : usesAdoPatCreate ? (
                <>
                  <Field label="Azure DevOps organization">
                    <Input
                      required
                      value={adoPatOrganization}
                      onChange={(e) => setAdoPatOrganization(e.target.value)}
                      placeholder="contoso"
                    />
                  </Field>
                  <Field label={repoLabel}>
                    <Input
                      required
                      value={form.repo_full_name ?? ""}
                      onChange={(e) =>
                        setForm({ ...form, repo_full_name: e.target.value })
                      }
                      placeholder={repoPlaceholder}
                    />
                  </Field>
                  <Field label="Personal access token">
                    <Input
                      type="password"
                      required={!existingAdoPatConnection}
                      autoComplete="off"
                      value={adoPat}
                      onChange={(e) => setAdoPat(e.target.value)}
                    />
                    {existingAdoPatConnection ? (
                      <p className="text-muted-foreground text-xs">
                        Leave blank to use the existing Azure DevOps PAT team
                        connection
                        {existingAdoPatConnection.instance_url
                          ? ` for ${existingAdoPatConnection.instance_url}`
                          : ""}
                        .
                      </p>
                    ) : null}
                  </Field>
                </>
              ) : usesBitbucketPatCreate ? (
                <>
                  <Field label={repoLabel}>
                    <Input
                      required
                      value={form.repo_full_name ?? ""}
                      onChange={(e) =>
                        setForm({ ...form, repo_full_name: e.target.value })
                      }
                      placeholder={repoPlaceholder}
                    />
                  </Field>
                  <Field label="App Password">
                    <Input
                      type="password"
                      required={!existingBitbucketPatConnection}
                      autoComplete="off"
                      value={bitbucketPat}
                      onChange={(e) => setBitbucketPat(e.target.value)}
                    />
                    {existingBitbucketPatConnection ? (
                      <p className="text-muted-foreground text-xs">
                        Leave blank to use the existing Bitbucket App Password team
                        connection.
                      </p>
                    ) : null}
                  </Field>
                </>
              ) : usesBitbucketDcPatCreate ? (
                <>
                  <Field label="Bitbucket Data Center URL">
                    <Input
                      required
                      value={bitbucketDcInstanceUrl}
                      onChange={(e) => setBitbucketDcInstanceUrl(e.target.value)}
                      placeholder="https://bitbucket.example.com"
                    />
                  </Field>
                  <Field label={repoLabel}>
                    <Input
                      required
                      value={form.repo_full_name ?? ""}
                      onChange={(e) =>
                        setForm({ ...form, repo_full_name: e.target.value })
                      }
                      placeholder={repoPlaceholder}
                    />
                  </Field>
                  <Field label="HTTP access token">
                    <Input
                      type="password"
                      required
                      autoComplete="off"
                      value={bitbucketDcPat}
                      onChange={(e) => setBitbucketDcPat(e.target.value)}
                    />
                  </Field>
                </>
              ) : (
                <GitConnectionRepoPicker
                  teamId={teamId}
                  gitProvider={form.git_provider ?? "github"}
                  authTypeFilter={
                    !isEdit && isGitHub && githubConnectMethod === "app"
                      ? "app"
                      : !isEdit && isGitLab && gitlabConnectMethod === "oauth"
                        ? "oauth"
                        : !isEdit && isAzureDevOps && adoConnectMethod === "oauth"
                          ? "oauth"
                          : !isEdit && isBitbucket && bitbucketConnectMethod === "oauth"
                            ? "oauth"
                            : undefined
                  }
                  connectionId={form.connection_id ?? ""}
                  onConnectionChange={(nextConnectionId) =>
                    setForm({ ...form, connection_id: nextConnectionId })
                  }
                  repoFullName={form.repo_full_name ?? ""}
                  externalRepoId={form.external_repo_id ?? ""}
                  onRepoChange={({ fullName, externalRepoId }) =>
                    setForm({
                      ...form,
                      repo_full_name: fullName,
                      external_repo_id: externalRepoId,
                    })
                  }
                />
              )}
            </>
          )}

          <Field label="LLM provider">
            <Select value={llmProviderId} onValueChange={setLlmProviderId}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Org default" />
              </SelectTrigger>
              <SelectContent position="popper">
                <SelectGroup>
                  <SelectItem value="__default__">Org default</SelectItem>
                  {enabledLlmProviders.map((provider) => (
                    <SelectItem key={provider.id} value={provider.id}>
                      {provider.name}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </Field>

          {isEdit && isGitLabSelfHosted && repo?.gitlab_base_url ? (
            <Field label="GitLab instance">
              <Input readOnly value={repo.gitlab_base_url} className="bg-muted" />
            </Field>
          ) : null}

          {isEdit && isGitLab && !isGitLabSelfHosted ? (
            <Field label="GitLab instance">
              <Input readOnly value={GITLAB_CLOUD_BASE_URL} className="bg-muted" />
            </Field>
          ) : null}

          {isEdit && isBitbucketDc && repo?.bitbucket_dc_base_url ? (
            <Field label="Bitbucket Data Center URL">
              <Input
                readOnly
                value={repo.bitbucket_dc_base_url}
                className="bg-muted"
              />
            </Field>
          ) : null}

          {isAzureDevOps ? (
            usesAdoOAuthAutoWebhook ? (
              <p className="text-sm text-muted-foreground">
                Pull request service hooks will be configured automatically on the
                Azure DevOps project when you create this repository.
              </p>
            ) : (
            <>
              <Field label="Webhook username">
                <Input
                  required={!isEdit}
                  value={adoWebhookUsername}
                  onChange={(e) => setAdoWebhookUsername(e.target.value)}
                  placeholder={
                    isEdit && repo?.ado_webhook_configured
                      ? "Configured"
                      : "Service hook basic auth username"
                  }
                />
              </Field>
              <Field
                label={
                  isEdit
                    ? "Webhook password (leave blank to keep)"
                    : "Webhook password"
                }
              >
                <Input
                  type="password"
                  required={!isEdit}
                  value={adoWebhookPassword}
                  onChange={(e) => setAdoWebhookPassword(e.target.value)}
                  placeholder={
                    isEdit
                      ? repo?.ado_webhook_configured
                        ? "Configured"
                        : "Not set"
                      : "Service hook basic auth password"
                  }
                />
              </Field>
            </>
            )
          ) : isGitLab ? (
            usesGitlabOAuthAutoWebhook ? (
              <p className="text-sm text-muted-foreground">
                Merge request webhooks will be configured automatically on the GitLab
                project when you create this repository.
              </p>
            ) : (
              <Field
                label={
                  isEdit
                    ? "Webhook signing token (leave blank to keep)"
                    : "Webhook signing token"
                }
              >
                <Input
                  type="password"
                  required={!isEdit && (usesGitlabPatCreate || currentConnection?.auth_type === "pat")}
                  value={gitlabWebhookSecret}
                  onChange={(e) => setGitlabWebhookSecret(e.target.value)}
                  placeholder={
                    isEdit
                      ? repo?.gitlab_webhook_secret_configured
                        ? "Configured"
                        : "Not set"
                      : "Signing token (whsec_...) from GitLab project webhook"
                  }
                />
              </Field>
            )
          ) : isBitbucket ? (
            usesBitbucketOAuthAutoWebhook ? (
              <p className="text-sm text-muted-foreground">
                Pull request webhooks will be configured automatically on the Bitbucket
                repository when you create this integration.
              </p>
            ) : (
            <Field
              label={
                isEdit
                  ? "Webhook secret (leave blank to keep)"
                  : "Webhook secret"
              }
            >
              <Input
                type="password"
                required={!isEdit}
                value={bitbucketWebhookSecret}
                onChange={(e) => setBitbucketWebhookSecret(e.target.value)}
                placeholder={
                  isEdit
                    ? repo?.bitbucket_webhook_secret_configured
                      ? "Configured"
                      : "Not set"
                    : "Secret from Bitbucket repository webhook"
                }
              />
            </Field>
            )
          ) : isBitbucketDc ? (
            <>
              <Field label="Webhook username">
                <Input
                  required={!isEdit}
                  value={bitbucketDcWebhookUsername}
                  onChange={(e) => setBitbucketDcWebhookUsername(e.target.value)}
                  placeholder={
                    isEdit && repo?.bitbucket_dc_webhook_configured
                      ? "Configured"
                      : "Inbound webhook basic auth username"
                  }
                />
              </Field>
              <Field
                label={
                  isEdit
                    ? "Webhook password (leave blank to keep)"
                    : "Webhook password"
                }
              >
                <Input
                  type="password"
                  required={!isEdit}
                  value={bitbucketDcWebhookPassword}
                  onChange={(e) => setBitbucketDcWebhookPassword(e.target.value)}
                  placeholder={
                    isEdit
                      ? repo?.bitbucket_dc_webhook_configured
                        ? "Configured"
                        : "Not set"
                      : "Inbound webhook basic auth password"
                  }
                />
              </Field>
            </>
          ) : isGitHub ? (
            usesGithubAppWebhook ? (
              <p className="text-sm text-muted-foreground">
                Pull request webhooks are delivered through the Cogito Review GitHub
                App. No repository webhook secret is required.
              </p>
            ) : (
              <Field
                label={
                  isEdit
                    ? "Webhook secret (leave blank to keep)"
                    : "Webhook secret"
                }
              >
                <Input
                  type="password"
                  required={!isEdit}
                  value={webhookSecret}
                  onChange={(e) => setWebhookSecret(e.target.value)}
                  placeholder={
                    isEdit
                      ? repo?.github_webhook_secret_configured
                        ? "Configured"
                        : "Not set"
                      : undefined
                  }
                />
              </Field>
            )
          ) : null}

          {webhookUrl ? (
            <Field label="Webhook URL">
              <div className="flex items-center gap-2">
                <Input readOnly value={webhookUrl} className="font-mono text-xs" />
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="shrink-0"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(webhookUrl)
                      toast.success("Webhook URL copied")
                    } catch {
                      toast.error("Could not copy webhook URL")
                    }
                  }}
                >
                  <Copy className="size-4" />
                </Button>
              </div>
            </Field>
          ) : null}

          {isEdit ? (
            <Field label="System prompt">
              <Textarea
                rows={4}
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                placeholder="Leave empty to use the default cogito-review prompt"
              />
            </Field>
          ) : null}
        </div>

        <DialogFooter className="w-full shrink-0 flex-row items-center justify-between gap-2 border-t px-6 py-4 sm:justify-between">
          <div className="flex items-center gap-2">
            {isEdit ? (
              <Button
                type="button"
                variant="destructive"
                disabled={isPending}
                onClick={() => setDeleteConfirmOpen(true)}
              >
                Delete
              </Button>
            ) : null}
            {onBack ? (
              <Button
                type="button"
                variant="ghost"
                disabled={isPending}
                onClick={onBack}
              >
                <ArrowLeft data-icon="inline-start" />
                Back
              </Button>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={isPending}
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isPending}>
              {isEdit ? "Save changes" : "Create repository"}
            </Button>
          </div>
        </DialogFooter>
      </form>
    </>
  )
}

function RepoIntegrationCreateFlow({
  teamId,
  sessionKey,
  onOpenChange,
  onDeleted,
  onStepChange,
}: {
  teamId: string
  sessionKey: number
  onOpenChange: (open: boolean) => void
  onDeleted?: () => void
  onStepChange?: (onPicker: boolean) => void
}) {
  const [selectedProviderId, setSelectedProviderId] =
    useState<GitProviderPickerId | null>(null)

  const preset = selectedProviderId
    ? getGitProvider(selectedProviderId)
    : undefined

  function selectProvider(providerId: GitProviderPickerId) {
    setSelectedProviderId(providerId)
    onStepChange?.(false)
  }

  function goBackToPicker() {
    setSelectedProviderId(null)
    onStepChange?.(true)
  }

  if (selectedProviderId && preset) {
    return (
      <RepoIntegrationForm
        key={`create-${selectedProviderId}-${sessionKey}`}
        teamId={teamId}
        preset={preset}
        onOpenChange={onOpenChange}
        onBack={goBackToPicker}
        onDeleted={onDeleted}
      />
    )
  }

  return (
    <>
      <DialogHeader className="shrink-0 border-b px-6 py-4">
        <DialogTitle>Add repository</DialogTitle>
        <DialogDescription>
          Choose a Git provider to connect a repository for code reviews.
        </DialogDescription>
      </DialogHeader>
      <ProviderPicker
        key={sessionKey}
        onSelect={selectProvider}
      />
    </>
  )
}

function RepoIntegrationCreateDialogContent({
  teamId,
  sessionKey,
  onOpenChange,
  onDeleted,
}: {
  teamId: string
  sessionKey: number
  onOpenChange: (open: boolean) => void
  onDeleted?: () => void
}) {
  const [onPicker, setOnPicker] = useState(true)

  return (
    <DialogContent
      className={cn(
        "flex max-h-[90vh] flex-col gap-0 overflow-hidden p-0",
        onPicker
          ? "w-full max-w-[calc(100%-2rem)] sm:max-w-[30rem]"
          : "sm:max-w-xl",
      )}
    >
      <RepoIntegrationCreateFlow
        teamId={teamId}
        sessionKey={sessionKey}
        onOpenChange={onOpenChange}
        onDeleted={onDeleted}
        onStepChange={setOnPicker}
      />
    </DialogContent>
  )
}

export function RepoIntegrationDialog({
  teamId,
  open,
  onOpenChange,
  repo,
  sessionKey,
  onDeleted,
}: RepoIntegrationDialogProps) {
  const isEdit = Boolean(repo)
  const formKey = `${repo?.id ?? "create"}-${sessionKey}`

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        isEdit ? (
          <DialogContent className="flex max-h-[90vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-xl">
            <RepoIntegrationForm
              key={formKey}
              teamId={teamId}
              repo={repo}
              onOpenChange={onOpenChange}
              onDeleted={onDeleted}
            />
          </DialogContent>
        ) : (
          <RepoIntegrationCreateDialogContent
            key={sessionKey}
            teamId={teamId}
            sessionKey={sessionKey}
            onOpenChange={onOpenChange}
            onDeleted={onDeleted}
          />
        )
      ) : null}
    </Dialog>
  )
}
