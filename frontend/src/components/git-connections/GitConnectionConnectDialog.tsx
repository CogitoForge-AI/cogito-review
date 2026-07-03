import { useState } from "react"
import { toast } from "sonner"

import { apiErrorMessage } from "@/api/client"
import type { GitConnectionCreate } from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import { ProviderPicker } from "@/components/settings/repo-integration/ProviderPicker"
import {
  getGitProvider,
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
import { useCreateGitConnection } from "@/hooks/use-git-connections"

type GitConnectionConnectDialogProps = {
  teamId: string
  open: boolean
  onOpenChange: (open: boolean) => void
  sessionKey: number
}

function GitConnectionConnectDialogContent({
  teamId,
  onOpenChange,
}: {
  teamId: string
  onOpenChange: (open: boolean) => void
}) {
  const createConnection = useCreateGitConnection(teamId)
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
            Choose a provider to connect once for this team. OAuth and GitHub App
            flows will be available in upcoming releases.
          </DialogDescription>
        </DialogHeader>
        <ProviderPicker onSelect={handleProviderSelect} />
      </>
    )
  }

  if (!preset) {
    return null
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
        {preset.requireGitlabBaseUrl ? (
          <Field label="GitLab instance URL">
            <Input
              required
              value={instanceUrl}
              onChange={(event) => setInstanceUrl(event.target.value)}
              placeholder="https://gitlab.example.com"
            />
          </Field>
        ) : null}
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
