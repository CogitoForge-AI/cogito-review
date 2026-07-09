import { useMemo, useState } from "react"
import { toast } from "sonner"

import { apiErrorMessage } from "@/api/client"
import { Field } from "@/components/forms/Field"
import { ProviderPicker } from "@/components/settings/repo-integration/ProviderPicker"
import {
  getGitProvider,
  GITLAB_CLOUD_BASE_URL,
  providerIdsWithConnectionMethods,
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
  githubOAuthPendingKey,
  gitlabOAuthPendingKey,
  bitbucketOAuthPendingKey,
  useAdoOAuthAuthorizeUrl,
  useAdoOAuthRedirectUri,
  useBitbucketOAuthAuthorizeUrl,
  useBitbucketOAuthRedirectUri,
  useGithubAppInstallUrl,
  useGithubAppStatus,
  useGithubOAuthAuthorizeUrl,
  useGithubOAuthRedirectUri,
  useGitlabOAuthAuthorizeUrl,
  useGitlabOAuthRedirectUri,
  useGitProviderCapabilities,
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

function GitHubOAuthConnectForm({
  teamId,
  onBack,
}: {
  teamId: string
  onBack: () => void
}) {
  const githubOAuthAuthorize = useGithubOAuthAuthorizeUrl(teamId)
  const githubOAuthRedirectUri = useGithubOAuthRedirectUri()
  const [clientId, setClientId] = useState("")
  const [clientSecret, setClientSecret] = useState("")

  const redirectUri =
    githubOAuthRedirectUri.data?.redirect_uri ??
    "http://localhost:8000/api/v1/github/oauth/callback"

  async function handleOAuthConnect() {
    if (!clientId.trim() || !clientSecret.trim()) {
      toast.error("Enter Client ID and Client Secret")
      return
    }
    try {
      const result = await githubOAuthAuthorize.mutateAsync({
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
      })
      sessionStorage.setItem(githubOAuthPendingKey(teamId), "1")
      window.location.assign(result.url)
    } catch (error) {
      toast.error(apiErrorMessage(error, "Failed to start GitHub OAuth"))
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Connect GitHub OAuth</DialogTitle>
        <DialogDescription>
          Register a GitHub OAuth App and authorize Cogito Review for this team.
          Repository access is granted through OAuth scopes; no personal access token
          is stored on the connection.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-3 py-2">
        <Field label="Client ID">
          <Input
            required
            value={clientId}
            onChange={(event) => setClientId(event.target.value)}
          />
        </Field>
        <Field label="Client Secret">
          <Input
            type="password"
            required
            value={clientSecret}
            onChange={(event) => setClientSecret(event.target.value)}
          />
        </Field>
        <p className="text-muted-foreground text-xs">
          Create an OAuth App under GitHub → Settings → Developer settings → OAuth
          Apps. Set the callback URL to{" "}
          <code className="text-[11px] break-all">{redirectUri}</code>, enable{" "}
          <strong>refresh tokens</strong>, and request scopes{" "}
          <code className="text-[11px]">repo</code>,{" "}
          <code className="text-[11px]">read:user</code>, and{" "}
          <code className="text-[11px]">admin:repo_hook</code>.
        </p>
        <DialogFooter className="px-0 pt-2">
          <Button type="button" variant="outline" onClick={onBack}>
            Back
          </Button>
          <Button
            type="button"
            onClick={handleOAuthConnect}
            disabled={githubOAuthAuthorize.isPending}
          >
            Connect with GitHub OAuth
          </Button>
        </DialogFooter>
      </div>
    </>
  )
}

function GitConnectionConnectDialogContent({
  teamId,
}: {
  teamId: string
}) {
  const capabilities = useGitProviderCapabilities()
  const githubAppStatus = useGithubAppStatus()
  const githubAppInstall = useGithubAppInstallUrl(teamId)
  const [step, setStep] = useState<"pick" | "configure">("pick")
  const [preset, setPreset] = useState<GitProviderDefinition | null>(null)
  const [githubMethod, setGithubMethod] = useState<"app" | "oauth" | null>(null)

  const connectableProviderIds = useMemo(
    () =>
      capabilities.data
        ? providerIdsWithConnectionMethods(capabilities.data.items)
        : undefined,
    [capabilities.data],
  )

  function handleProviderSelect(providerId: GitProviderPickerId) {
    const definition = getGitProvider(providerId)
    if (!definition) return
    setPreset(definition)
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

  if (step === "pick") {
    return (
      <>
        <DialogHeader>
          <DialogTitle>Connect Git provider</DialogTitle>
        </DialogHeader>
        <ProviderPicker
          forGitConnections
          allowedProviderIds={connectableProviderIds}
          onSelect={handleProviderSelect}
        />
      </>
    )
  }

  if (!preset) {
    return null
  }

  if (preset.gitProvider === "github") {
    if (githubMethod === null) {
      const configured = githubAppStatus.data?.configured ?? false
      return (
        <>
          <DialogHeader>
            <DialogTitle>Connect {preset.label}</DialogTitle>
            <DialogDescription>
              Choose how this team connects to GitHub. GitHub App is recommended for
              organizations with a platform-managed app; OAuth App uses credentials
              your team registers on GitHub.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3 py-4">
            <Button
              type="button"
              variant="outline"
              className="h-auto flex-col items-start gap-1 px-4 py-3 text-left"
              disabled={!configured}
              onClick={() => setGithubMethod("app")}
            >
              <span className="font-medium">GitHub App</span>
              <span className="text-muted-foreground text-xs font-normal">
                {configured
                  ? "Install the platform GitHub App and select repositories."
                  : "Not configured. Ask your platform administrator to set up the GitHub App."}
              </span>
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-auto flex-col items-start gap-1 px-4 py-3 text-left"
              onClick={() => setGithubMethod("oauth")}
            >
              <span className="font-medium">GitHub OAuth App</span>
              <span className="text-muted-foreground text-xs font-normal">
                Register your team&apos;s OAuth App with Client ID and Secret.
              </span>
            </Button>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setStep("pick")}>
              Back
            </Button>
          </DialogFooter>
        </>
      )
    }

    if (githubMethod === "oauth") {
      return (
        <GitHubOAuthConnectForm
          teamId={teamId}
          onBack={() => setGithubMethod(null)}
        />
      )
    }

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
              GitHub App is not configured. Ask your platform administrator to
              configure it under Settings → System → GitHub App.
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
            onClick={() => setGithubMethod(null)}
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

  return null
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
          />
        </DialogContent>
      ) : null}
    </Dialog>
  )
}
