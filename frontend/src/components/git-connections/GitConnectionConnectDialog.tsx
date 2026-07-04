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
  adoOAuthPendingKey,
  githubAppInstallPendingKey,
  gitlabOAuthPendingKey,
  bitbucketOAuthPendingKey,
  useAdoOAuthAuthorizeUrl,
  useAdoOAuthRedirectUri,
  useBitbucketOAuthAuthorizeUrl,
  useBitbucketOAuthRedirectUri,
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

function GitLabOAuthConnectForm({
  preset,
  teamId,
  onBack,
}: {
  preset: GitProviderDefinition
  teamId: string
  onBack: () => void
}) {
  const gitlabOAuthAuthorize = useGitlabOAuthAuthorizeUrl(teamId)
  const gitlabOAuthRedirectUri = useGitlabOAuthRedirectUri()
  const [instanceUrl, setInstanceUrl] = useState(
    preset.requireGitlabBaseUrl ? "" : GITLAB_CLOUD_BASE_URL,
  )
  const [clientId, setClientId] = useState("")
  const [clientSecret, setClientSecret] = useState("")

  const redirectUri =
    gitlabOAuthRedirectUri.data?.redirect_uri ??
    "http://localhost:8000/api/v1/gitlab/oauth/callback"
  const isSelfHosted = preset.requireGitlabBaseUrl === true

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
          Register a GitLab OAuth application and authorize Cogito Review for this
          team. Repository access is granted through OAuth scopes; no personal access
          token is stored on the connection.
        </DialogDescription>
      </DialogHeader>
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
          Applications). Enable <strong>Confidential</strong>, set the redirect URI
          to{" "}
          <code className="text-[11px] break-all">{redirectUri}</code>, and scopes{" "}
          <code className="text-[11px]">api</code>,{" "}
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
    </>
  )
}

function AdoOAuthConnectForm({
  preset,
  teamId,
  onBack,
}: {
  preset: GitProviderDefinition
  teamId: string
  onBack: () => void
}) {
  const adoOAuthAuthorize = useAdoOAuthAuthorizeUrl(teamId)
  const adoOAuthRedirectUri = useAdoOAuthRedirectUri()
  const [organization, setOrganization] = useState("")
  const [tenantId, setTenantId] = useState("")
  const [clientId, setClientId] = useState("")
  const [clientSecret, setClientSecret] = useState("")

  const redirectUri =
    adoOAuthRedirectUri.data?.redirect_uri ??
    "http://localhost:8000/api/v1/ado/oauth/callback"

  async function handleOAuthConnect() {
    if (!organization.trim()) {
      toast.error("Enter Azure DevOps organization name")
      return
    }
    if (!tenantId.trim() || !clientId.trim() || !clientSecret.trim()) {
      toast.error("Enter Tenant ID, Application ID, and Client secret")
      return
    }
    try {
      const result = await adoOAuthAuthorize.mutateAsync({
        organization: organization.trim(),
        tenant_id: tenantId.trim(),
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
      })
      sessionStorage.setItem(adoOAuthPendingKey(teamId), "1")
      window.location.assign(result.url)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to start Azure DevOps OAuth"))
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Connect {preset.label}</DialogTitle>
        <DialogDescription>
          Register a Microsoft Entra application and authorize Cogito Review for
          this team. Repository access is granted through OAuth scopes; no personal
          access token is stored on the connection.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-3 py-2">
        <Field label="Azure DevOps organization">
          <Input
            required
            value={organization}
            onChange={(event) => setOrganization(event.target.value)}
            placeholder="contoso"
          />
        </Field>
        <Field label="Entra tenant ID">
          <Input
            required
            value={tenantId}
            onChange={(event) => setTenantId(event.target.value)}
            placeholder="00000000-0000-0000-0000-000000000000"
          />
        </Field>
        <Field label="Application (client) ID">
          <Input
            required
            value={clientId}
            onChange={(event) => setClientId(event.target.value)}
          />
        </Field>
        <Field label="Client secret">
          <Input
            type="password"
            required
            value={clientSecret}
            onChange={(event) => setClientSecret(event.target.value)}
          />
        </Field>
        <p className="text-muted-foreground text-xs">
          Create an app registration in Microsoft Entra ID and grant Azure DevOps
          API permissions (Code read/write, Project read). Set the redirect URI to{" "}
          <code className="text-[11px] break-all">{redirectUri}</code> and add
          delegated scope{" "}
          <code className="text-[11px]">
            499b84ac-1321-427f-aa17-267ca6975798/.default
          </code>
          .
        </p>
        <DialogFooter className="px-0 pt-2">
          <Button type="button" variant="outline" onClick={onBack}>
            Back
          </Button>
          <Button
            type="button"
            onClick={handleOAuthConnect}
            disabled={adoOAuthAuthorize.isPending}
          >
            Connect with Microsoft
          </Button>
        </DialogFooter>
      </div>
    </>
  )
}

function BitbucketOAuthConnectForm({
  preset,
  teamId,
  onBack,
}: {
  preset: GitProviderDefinition
  teamId: string
  onBack: () => void
}) {
  const bitbucketOAuthAuthorize = useBitbucketOAuthAuthorizeUrl(teamId)
  const bitbucketOAuthRedirectUri = useBitbucketOAuthRedirectUri()
  const [workspace, setWorkspace] = useState("")
  const [clientId, setClientId] = useState("")
  const [clientSecret, setClientSecret] = useState("")

  const redirectUri =
    bitbucketOAuthRedirectUri.data?.redirect_uri ??
    "http://localhost:8000/api/v1/bitbucket/oauth/callback"

  async function handleOAuthConnect() {
    if (!workspace.trim()) {
      toast.error("Enter workspace slug")
      return
    }
    if (!clientId.trim() || !clientSecret.trim()) {
      toast.error("Enter OAuth Key and Secret")
      return
    }
    try {
      const result = await bitbucketOAuthAuthorize.mutateAsync({
        workspace: workspace.trim(),
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
      })
      sessionStorage.setItem(bitbucketOAuthPendingKey(teamId), "1")
      window.location.assign(result.url)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to start Bitbucket OAuth"))
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Connect {preset.label}</DialogTitle>
        <DialogDescription>
          Register a Bitbucket OAuth consumer in your workspace and authorize Cogito
          Review for this team. Repository access is granted through OAuth consumer
          permissions; no App Password is stored on the connection.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-3 py-2">
        <Field label="Workspace slug">
          <Input
            required
            value={workspace}
            onChange={(event) => setWorkspace(event.target.value)}
            placeholder="acme-corp"
          />
        </Field>
        <Field label="OAuth Key">
          <Input
            required
            value={clientId}
            onChange={(event) => setClientId(event.target.value)}
          />
        </Field>
        <Field label="OAuth Secret">
          <Input
            type="password"
            required
            value={clientSecret}
            onChange={(event) => setClientSecret(event.target.value)}
          />
        </Field>
        <p className="text-muted-foreground text-xs">
          Create an OAuth consumer under Workspace settings → OAuth consumers. Set
          the callback URL to{" "}
          <code className="text-[11px] break-all">{redirectUri}</code> and enable
          permissions for <code className="text-[11px]">repository</code>,{" "}
          <code className="text-[11px]">pullrequest</code>,{" "}
          <code className="text-[11px]">pullrequest:write</code>,{" "}
          <code className="text-[11px]">webhook</code>,{" "}
          <code className="text-[11px]">pipeline</code> (read CI), and{" "}
          <code className="text-[11px]">account</code>.
        </p>
        <DialogFooter className="px-0 pt-2">
          <Button type="button" variant="outline" onClick={onBack}>
            Back
          </Button>
          <Button
            type="button"
            onClick={handleOAuthConnect}
            disabled={bitbucketOAuthAuthorize.isPending}
          >
            Connect with Bitbucket
          </Button>
        </DialogFooter>
      </div>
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
    if (preset.requireBitbucketDcBaseUrl) {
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
            Choose a provider to connect once for this team. GitHub uses the Cogito
            Review GitHub App; GitLab, Azure DevOps, and Bitbucket use OAuth.
          </DialogDescription>
        </DialogHeader>
        <ProviderPicker forGitConnections onSelect={handleProviderSelect} />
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
              app and select repositories. After installation, return to this tab —
              the connection will sync automatically.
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
      <GitLabOAuthConnectForm
        preset={preset}
        teamId={teamId}
        onBack={() => setStep("pick")}
      />
    )
  }

  if (preset.gitProvider === "azure-devops") {
    return (
      <AdoOAuthConnectForm
        preset={preset}
        teamId={teamId}
        onBack={() => setStep("pick")}
      />
    )
  }

  if (preset.gitProvider === "bitbucket") {
    return (
      <BitbucketOAuthConnectForm
        preset={preset}
        teamId={teamId}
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
