import { ArrowLeft, Copy } from "lucide-react"
import { useMemo, useState } from "react"
import { toast } from "sonner"

import { apiBaseUrl, apiErrorMessage } from "@/api/client"
import type {
  GitCredentialMethod,
  RepoIntegration,
  RepoIntegrationCreate,
  RepoIntegrationUpdate,
} from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import { ConfirmDialog } from "@/components/patterns/confirm-dialog"
import { ConnectionRepoFlow } from "@/components/repo-integration/ConnectionRepoFlow"
import { CredentialMethodPicker } from "@/components/repo-integration/CredentialMethodPicker"
import { PatRepoFlow } from "@/components/repo-integration/PatRepoFlow"
import { ProviderPicker } from "@/components/settings/repo-integration/ProviderPicker"
import {
  connectionAuthTypeFilter,
  defaultCredentialMethod,
  getGitProvider,
  getGitProviderForStoredValue,
  getProviderCapabilities,
  GIT_PROVIDER_OPTIONS,
  GITLAB_CLOUD_BASE_URL,
  isGitLabCloudUrl,
  providerIdsWithRepoMethods,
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
  useGitConnections,
  useGitProviderCapabilities,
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
    connection_id: repo.connection_id ?? undefined,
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
  const capabilities = useGitProviderCapabilities()
  const createRepo = useCreateRepoIntegration(teamId)
  const updateRepo = useUpdateRepoIntegration(teamId)
  const deleteRepo = useDeleteRepoIntegration(teamId)
  const enabledLlmProviders = (llmProviders.data?.items ?? []).filter(
    (provider) => provider.enabled,
  )

  const providerCaps = useMemo(() => {
    const gitProvider =
      preset?.gitProvider ?? repo?.git_provider ?? "github"
    return getProviderCapabilities(capabilities.data?.items ?? [], gitProvider)
  }, [capabilities.data?.items, preset?.gitProvider, repo?.git_provider])

  const [form, setForm] = useState(() =>
    preset ? repoFormFromGitProvider(preset) : repoFormFromIntegration(repo),
  )
  const [credentialMethod, setCredentialMethod] = useState<GitCredentialMethod>(
    () =>
      isEdit
        ? (repo?.credential_method ?? "connection")
        : defaultCredentialMethod(providerCaps),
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
  const [patToken, setPatToken] = useState("")
  const [gitlabPatInstanceUrl, setGitlabPatInstanceUrl] = useState(
    () => preset?.gitlabBaseUrlDefault ?? GITLAB_CLOUD_BASE_URL,
  )
  const [adoPatOrganization, setAdoPatOrganization] = useState("")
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
  const usesPatCreate = !isEdit && credentialMethod === "pat"
  const usesConnectionCreate = !isEdit && credentialMethod === "connection"
  const normalizedGitlabPatInstanceUrl = isGitLabSelfHosted
    ? gitlabPatInstanceUrl.trim().replace(/\/$/, "")
    : ""
  const normalizedAdoPatOrganization = adoPatOrganization.trim().toLowerCase()
  const normalizedBitbucketDcInstanceUrl = bitbucketDcInstanceUrl
    .trim()
    .replace(/\/$/, "")

  const connectionAuthFilter = providerCaps
    ? connectionAuthTypeFilter(
        form.git_provider ?? "github",
        providerCaps.connection_methods,
      )
    : undefined

  const selectedConnectionAuthType =
    currentConnection?.auth_type ?? connectionAuthFilter

  const usesGithubAppWebhook =
    isGitHub &&
    (usesConnectionCreate ||
      (isEdit && repo?.credential_method === "connection")) &&
    selectedConnectionAuthType === "app"
  const usesGithubOAuthAutoWebhook =
    isGitHub && usesConnectionCreate && selectedConnectionAuthType === "oauth"
  const usesGitlabOAuthAutoWebhook =
    isGitLab &&
    usesConnectionCreate &&
    connectionAuthFilter === "oauth"
  const usesAdoOAuthAutoWebhook =
    isAzureDevOps && usesConnectionCreate && connectionAuthFilter === "oauth"
  const usesBitbucketOAuthAutoWebhook =
    isBitbucket && usesConnectionCreate && connectionAuthFilter === "oauth"

  const isPending =
    createRepo.isPending || updateRepo.isPending || deleteRepo.isPending

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    const repoFullName = form.repo_full_name?.trim() ?? ""

    if (!isEdit) {
      if (usesPatCreate) {
        if (!repoFullName) {
          toast.error("Enter a repository")
          return
        }
        if (!patToken.trim()) {
          toast.error("Enter an access token")
          return
        }
        if (isGitLabSelfHosted && !normalizedGitlabPatInstanceUrl) {
          toast.error("Enter a GitLab instance URL")
          return
        }
        if (isAzureDevOps && !normalizedAdoPatOrganization) {
          toast.error("Enter an Azure DevOps organization")
          return
        }
        if (isBitbucketDc && !normalizedBitbucketDcInstanceUrl) {
          toast.error("Enter a Bitbucket Data Center URL")
          return
        }
        if (isGitHub && usesPatCreate && !webhookSecret.trim()) {
          toast.error("Enter a webhook secret")
          return
        }
        if (isGitLab && !gitlabWebhookSecret.trim()) {
          toast.error("Enter a webhook signing token")
          return
        }
        if (isAzureDevOps && (!adoWebhookUsername.trim() || !adoWebhookPassword.trim())) {
          toast.error("Enter webhook username and password")
          return
        }
        if (isBitbucket && !bitbucketWebhookSecret.trim()) {
          toast.error("Enter a webhook secret")
          return
        }
        if (
          isBitbucketDc &&
          (!bitbucketDcWebhookUsername.trim() || !bitbucketDcWebhookPassword.trim())
        ) {
          toast.error("Enter webhook username and password")
          return
        }
      } else if (!form.connection_id) {
        toast.error("Select a Git connection first")
        return
      } else if (!repoFullName) {
        toast.error("Select a repository")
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
          external_repo_id: form.external_repo_id,
          name: form.name?.trim() || deriveRepoName(repoFullName),
          git_provider: form.git_provider,
          repo_full_name: repoFullName,
          system_prompt: systemPrompt,
          enabled: true,
          llm_provider_id:
            llmProviderId === "__default__" ? null : llmProviderId,
        }

        if (usesPatCreate) {
          payload.token = patToken.trim()
          if (isGitLab && normalizedGitlabPatInstanceUrl) {
            payload.gitlab_base_url = normalizedGitlabPatInstanceUrl
          }
          if (isAzureDevOps) {
            payload.ado_organization = normalizedAdoPatOrganization
          }
          if (isBitbucketDc) {
            payload.bitbucket_dc_base_url = normalizedBitbucketDcInstanceUrl
          }
        } else {
          payload.connection_id = form.connection_id
        }

        if (isAzureDevOps && !usesAdoOAuthAutoWebhook) {
          payload.ado_webhook_username = adoWebhookUsername
          payload.ado_webhook_password = adoWebhookPassword
        } else if (isGitLab && !usesGitlabOAuthAutoWebhook) {
          payload.gitlab_webhook_secret = gitlabWebhookSecret
        } else if (isBitbucket && !usesBitbucketOAuthAutoWebhook) {
          payload.bitbucket_webhook_secret = bitbucketWebhookSecret
        } else if (isBitbucketDc) {
          payload.bitbucket_dc_webhook_username = bitbucketDcWebhookUsername
          payload.bitbucket_dc_webhook_password = bitbucketDcWebhookPassword
        } else if (!usesGithubAppWebhook && !usesGithubOAuthAutoWebhook) {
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

  const availableCredentialMethods = providerCaps?.repo_methods ?? [
    "connection",
    "pat",
  ]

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
                  if (value === "gitlab" || value === "gitlab-self-hosted") {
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
              {repo?.credential_method === "connection" ? (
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
              ) : (
                <Field label="Credential method">
                  <Input
                    readOnly
                    value="Personal access token (per repository)"
                    className="bg-muted"
                  />
                </Field>
              )}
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
              {displayPreset ? (
                <CredentialMethodPicker
                  gitProvider={form.git_provider ?? displayPreset.gitProvider}
                  credentialMethod={credentialMethod}
                  availableMethods={availableCredentialMethods}
                  onChange={setCredentialMethod}
                />
              ) : null}

              {usesPatCreate && displayPreset ? (
                <PatRepoFlow
                  preset={displayPreset}
                  form={form}
                  onFormChange={setForm}
                  token={patToken}
                  onTokenChange={setPatToken}
                  gitlabInstanceUrl={gitlabPatInstanceUrl}
                  onGitlabInstanceUrlChange={setGitlabPatInstanceUrl}
                  adoOrganization={adoPatOrganization}
                  onAdoOrganizationChange={setAdoPatOrganization}
                  bitbucketDcInstanceUrl={bitbucketDcInstanceUrl}
                  onBitbucketDcInstanceUrlChange={setBitbucketDcInstanceUrl}
                  isGitLabSelfHosted={isGitLabSelfHosted}
                  repoLabel={repoLabel}
                  repoPlaceholder={repoPlaceholder}
                />
              ) : usesConnectionCreate ? (
                <ConnectionRepoFlow
                  teamId={teamId}
                  gitProvider={form.git_provider ?? "github"}
                  authTypeFilter={connectionAuthFilter}
                  form={form}
                  onFormChange={setForm}
                />
              ) : null}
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
                  required={
                    !isEdit &&
                    (usesPatCreate ||
                      repo?.credential_method === "pat" ||
                      currentConnection?.auth_type === "pat")
                  }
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
            ) : usesGithubOAuthAutoWebhook ? (
              <p className="text-sm text-muted-foreground">
                Pull request webhooks will be configured automatically on the GitHub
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
                  required={!isEdit && (usesPatCreate || repo?.credential_method === "pat")}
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
  const capabilities = useGitProviderCapabilities()
  const [selectedProviderId, setSelectedProviderId] =
    useState<GitProviderPickerId | null>(null)

  const integratableProviderIds = useMemo(
    () =>
      capabilities.data
        ? providerIdsWithRepoMethods(capabilities.data.items)
        : undefined,
    [capabilities.data],
  )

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
        allowedProviderIds={integratableProviderIds}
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
