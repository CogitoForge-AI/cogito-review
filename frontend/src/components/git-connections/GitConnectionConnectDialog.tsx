import { useState } from "react"
import { toast } from "sonner"

import { apiErrorMessage } from "@/api/client"
import type { GitConnectionCreate } from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import { ProviderPicker } from "@/components/settings/repo-integration/ProviderPicker"
import {
  getGitProvider,
  GITLAB_CLOUD_BASE_URL,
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
  githubAppInstallPendingKey,
  gitlabOAuthPendingKey,
  useCreateGitConnection,
  useGithubAppInstallUrl,
  useGithubAppStatus,
  useGitlabOAuthAuthorizeUrl,
  useGitlabOAuthRedirectUri,
} from "@/hooks/use-git-connections"

type GitConnectionConnectDialogProps = {
  teamId: string
  open: boolean
  onOpenChange: (open: boolean) => void
  sessionKey: number
}

type GitLabConnectMethod = "oauth" | "pat"

function GitLabConnectForm({
  preset,
  teamId,
  onOpenChange,
  onBack,
}: {
  preset: GitProviderDefinition
  teamId: string
  onOpenChange: (open: boolean) => void
  onBack: () => void
}) {
  const createConnection = useCreateGitConnection(teamId)
  const gitlabOAuthAuthorize = useGitlabOAuthAuthorizeUrl(teamId)
  const gitlabOAuthRedirectUri = useGitlabOAuthRedirectUri()
  const [connectMethod, setConnectMethod] = useState<GitLabConnectMethod>("oauth")
  const [instanceUrl, setInstanceUrl] = useState(
    preset.requireGitlabBaseUrl ? "" : GITLAB_CLOUD_BASE_URL,
  )
  const [token, setToken] = useState("")
  const [clientId, setClientId] = useState("")
  const [clientSecret, setClientSecret] = useState("")

  const redirectUri =
    gitlabOAuthRedirectUri.data?.redirect_uri ??
    "http://localhost:8000/api/v1/gitlab/oauth/callback"
  const isSelfHosted = preset.requireGitlabBaseUrl === true

  async function handlePatSubmit(event: React.FormEvent) {
    event.preventDefault()
    const payload: GitConnectionCreate = {
      git_provider: preset.gitProvider,
      auth_type: "pat",
      token,
    }
    if (isSelfHosted) {
      payload.instance_url = instanceUrl.trim().replace(/\/$/, "")
    }
    try {
      await createConnection.mutateAsync(payload)
      toast.success("Git connection created")
      onOpenChange(false)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to connect Git provider"))
    }
  }

  async function handleOAuthConnect() {
    if (!clientId.trim() || !clientSecret.trim()) {
      toast.error("Enter Application ID and Secret")
      return
    }
    if (isSelfHosted && !instanceUrl.trim()) {
      toast.error("Enter GitLab instance URL")
      return
    }
    try {
      const result = await gitlabOAuthAuthorize.mutateAsync({
        instance_url: isSelfHosted ? instanceUrl.trim().replace(/\/$/, "") : "",
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
      })
      sessionStorage.setItem(gitlabOAuthPendingKey(teamId), "1")
      window.location.assign(result.url)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to start GitLab OAuth"))
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Connect {preset.label}</DialogTitle>
        <DialogDescription>
          Connect once for this team using OAuth or a personal access token.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-wrap gap-2 py-2">
        <Button
          type="button"
          size="sm"
          variant={connectMethod === "oauth" ? "default" : "outline"}
          onClick={() => setConnectMethod("oauth")}
        >
          OAuth
        </Button>
        <Button
          type="button"
          size="sm"
          variant={connectMethod === "pat" ? "default" : "outline"}
          onClick={() => setConnectMethod("pat")}
        >
          Personal access token
        </Button>
      </div>
      {connectMethod === "oauth" ? (
        <div className="flex flex-col gap-3 py-2">
          {isSelfHosted ? (
            <Field label="GitLab instance URL">
              <Input
                required
                value={instanceUrl}
                onChange={(event) => setInstanceUrl(event.target.value)}
                placeholder="http://gitlab.internal or https://gitlab.example.com"
              />
            </Field>
          ) : (
            <Field label="GitLab instance">
              <Input disabled value={GITLAB_CLOUD_BASE_URL} />
            </Field>
          )}
          <Field label="Application ID">
            <Input
              required
              value={clientId}
              onChange={(event) => setClientId(event.target.value)}
            />
          </Field>
          <Field label="Application Secret">
            <Input
              type="password"
              required
              value={clientSecret}
              onChange={(event) => setClientSecret(event.target.value)}
            />
          </Field>
          <p className="text-muted-foreground text-xs">
            Create an OAuth application on your GitLab instance (User Settings →
            Applications). Enable <strong>Confidential</strong>, set the redirect
            URI to{" "}
            <code className="text-[11px] break-all">{redirectUri}</code>, and
            scopes <code className="text-[11px]">api</code>,{" "}
            <code className="text-[11px]">read_repository</code>,{" "}
            <code className="text-[11px]">read_user</code>.
          </p>
          <DialogFooter className="px-0 pt-2">
            <Button type="button" variant="outline" onClick={onBack}>
              Back
            </Button>
            <Button
              type="button"
              onClick={handleOAuthConnect}
              disabled={gitlabOAuthAuthorize.isPending}
            >
              Connect with GitLab
            </Button>
          </DialogFooter>
        </div>
      ) : (
        <form onSubmit={handlePatSubmit}>
          <div className="flex flex-col gap-3 py-2">
            {isSelfHosted ? (
              <Field label="GitLab instance URL">
                <Input
                  required
                  value={instanceUrl}
                  onChange={(event) => setInstanceUrl(event.target.value)}
                  placeholder="http://gitlab.internal or https://gitlab.example.com"
                />
              </Field>
            ) : null}
            <Field label="Personal access token">
              <Input
                type="password"
                required
                value={token}
                onChange={(event) => setToken(event.target.value)}
              />
            </Field>
          </div>
          <DialogFooter className="px-0 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={onBack}
              disabled={createConnection.isPending}
            >
              Back
            </Button>
            <Button type="submit" disabled={createConnection.isPending}>
              Connect
            </Button>
          </DialogFooter>
        </form>
      )}
    </>
  )
}

function GitConnectionConnectDialogContent({
  teamId,
  onOpenChange,
}: {
  teamId: string
  onOpenChange: (open: boolean) => void
}) {
  const createConnection = useCreateGitConnection(teamId)
  const githubAppStatus = useGithubAppStatus()
  const githubAppInstall = useGithubAppInstallUrl(teamId)
  const [step, setStep] = useState<"pick" | "configure">("pick")
  const [preset, setPreset] = useState<GitProviderDefinition | null>(null)
  const [instanceUrl, setInstanceUrl] = useState("")
  const [token, setToken] = useState("")

  function handleProviderSelect(providerId: GitProviderPickerId) {
    const definition = getGitProvider(providerId)
    if (!definition) return
    setPreset(definition)
    setInstanceUrl(definition.gitlabBaseUrlDefault ?? "")
    setStep("configure")
  }

  async function handleGithubAppInstall() {
    try {
      const result = await githubAppInstall.mutateAsync()
      sessionStorage.setItem(githubAppInstallPendingKey(teamId), "1")
      window.location.assign(result.url)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to start GitHub App installation"))
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    if (!preset) return
    const payload: GitConnectionCreate = {
      git_provider: preset.gitProvider,
      auth_type: "pat",
      token,
    }
    if (preset.requireGitlabBaseUrl || preset.requireBitbucketDcBaseUrl) {
      payload.instance_url = instanceUrl.trim().replace(/\/$/, "")
    }
    try {
      await createConnection.mutateAsync(payload)
      toast.success("Git connection created")
      onOpenChange(false)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to connect Git provider"))
    }
  }

  if (step === "pick") {
    return (
      <>
        <DialogHeader>
          <DialogTitle>Connect Git provider</DialogTitle>
          <DialogDescription>
            Choose a provider to connect once for this team. GitHub uses the
            Cogito Review GitHub App; GitLab supports OAuth or personal access
            tokens.
          </DialogDescription>
        </DialogHeader>
        <ProviderPicker onSelect={handleProviderSelect} />
      </>
    )
  }

  if (!preset) {
    return null
  }

  if (preset.gitProvider === "github") {
    const configured = githubAppStatus.data?.configured ?? false
    return (
      <>
        <DialogHeader>
          <DialogTitle>Connect {preset.label}</DialogTitle>
          <DialogDescription>
            Install the Cogito Review GitHub App on your organization or account.
            Repository access is granted during installation; no personal access
            token is required.
          </DialogDescription>
        </DialogHeader>
        <div className="py-4">
          {!configured ? (
            <p className="text-sm text-muted-foreground">
              GitHub App is not configured on this server. Ask your platform
              administrator to set{" "}
              <code className="text-xs">COGITO_REVIEW_GITHUB_APP_*</code>{" "}
              environment variables.
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">
              You will be redirected to GitHub to install the{" "}
              {githubAppStatus.data?.slug
                ? `"${githubAppStatus.data.slug}"`
                : "Cogito Review"}{" "}
              app and select repositories. After installation, return to this
              tab — the connection will sync automatically.
            </p>
          )}
        </div>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => setStep("pick")}
            disabled={githubAppInstall.isPending}
          >
            Back
          </Button>
          <Button
            type="button"
            onClick={handleGithubAppInstall}
            disabled={!configured || githubAppInstall.isPending}
          >
            Install GitHub App
          </Button>
        </DialogFooter>
      </>
    )
  }

  if (preset.gitProvider === "gitlab") {
    return (
      <GitLabConnectForm
        preset={preset}
        teamId={teamId}
        onOpenChange={onOpenChange}
        onBack={() => setStep("pick")}
      />
    )
  }

  return (
    <form onSubmit={handleSubmit}>
      <DialogHeader>
        <DialogTitle>Connect {preset.label}</DialogTitle>
        <DialogDescription>
          Enter a personal access token with repository access. Credentials are
          stored encrypted and shared by repository integrations in this team.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-3 py-4">
        {preset.requireBitbucketDcBaseUrl ? (
          <Field label="Bitbucket Data Center URL">
            <Input
              required
              value={instanceUrl}
              onChange={(event) => setInstanceUrl(event.target.value)}
              placeholder="https://bitbucket.example.com"
            />
          </Field>
        ) : null}
        <Field label="Personal access token">
          <Input
            type="password"
            required
            value={token}
            onChange={(event) => setToken(event.target.value)}
          />
        </Field>
      </div>
      <DialogFooter>
        <Button
          type="button"
          variant="outline"
          onClick={() => setStep("pick")}
          disabled={createConnection.isPending}
        >
          Back
        </Button>
        <Button type="submit" disabled={createConnection.isPending}>
          Connect
        </Button>
      </DialogFooter>
    </form>
  )
}

export function GitConnectionConnectDialog({
  teamId,
  open,
  onOpenChange,
  sessionKey,
}: GitConnectionConnectDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <DialogContent className="max-w-lg">
          <GitConnectionConnectDialogContent
            key={sessionKey}
            teamId={teamId}
            onOpenChange={onOpenChange}
          />
        </DialogContent>
      ) : null}
    </Dialog>
  )
}
