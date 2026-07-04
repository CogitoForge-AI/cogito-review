import type { RepoIntegrationCreate } from "@/api/settings-types"
import { Field } from "@/components/forms/Field"
import {
  GITLAB_CLOUD_BASE_URL,
  patMethodLabel,
  type GitProviderDefinition,
} from "@/components/settings/repo-integration/providers"
import { Input } from "@/components/ui/input"

type PatRepoFlowProps = {
  preset: GitProviderDefinition
  form: RepoIntegrationCreate
  onFormChange: (next: RepoIntegrationCreate) => void
  token: string
  onTokenChange: (value: string) => void
  gitlabInstanceUrl: string
  onGitlabInstanceUrlChange: (value: string) => void
  adoOrganization: string
  onAdoOrganizationChange: (value: string) => void
  bitbucketDcInstanceUrl: string
  onBitbucketDcInstanceUrlChange: (value: string) => void
  isGitLabSelfHosted: boolean
  repoLabel: string
  repoPlaceholder: string
}

export function PatRepoFlow({
  preset,
  form,
  onFormChange,
  token,
  onTokenChange,
  gitlabInstanceUrl,
  onGitlabInstanceUrlChange,
  adoOrganization,
  onAdoOrganizationChange,
  bitbucketDcInstanceUrl,
  onBitbucketDcInstanceUrlChange,
  isGitLabSelfHosted,
  repoLabel,
  repoPlaceholder,
}: PatRepoFlowProps) {
  const gitProvider = form.git_provider ?? preset.gitProvider
  const isGitLab = gitProvider === "gitlab"
  const isAzureDevOps = gitProvider === "azure-devops"
  const isBitbucketDc = gitProvider === "bitbucket-dc"

  return (
    <>
      {isGitLab && isGitLabSelfHosted ? (
        <Field label="GitLab instance URL">
          <Input
            required
            value={gitlabInstanceUrl}
            onChange={(event) => onGitlabInstanceUrlChange(event.target.value)}
            placeholder="http://gitlab.internal or https://gitlab.example.com"
          />
        </Field>
      ) : null}

      {isGitLab && !isGitLabSelfHosted ? (
        <Field label="GitLab instance">
          <Input readOnly value={GITLAB_CLOUD_BASE_URL} className="bg-muted" />
        </Field>
      ) : null}

      {isAzureDevOps ? (
        <Field label="Azure DevOps organization">
          <Input
            required
            value={adoOrganization}
            onChange={(event) => onAdoOrganizationChange(event.target.value)}
            placeholder="contoso"
          />
        </Field>
      ) : null}

      {isBitbucketDc ? (
        <Field label="Bitbucket Data Center URL">
          <Input
            required
            value={bitbucketDcInstanceUrl}
            onChange={(event) =>
              onBitbucketDcInstanceUrlChange(event.target.value)
            }
            placeholder="https://bitbucket.example.com"
          />
        </Field>
      ) : null}

      <Field label={repoLabel}>
        <Input
          required
          value={form.repo_full_name ?? ""}
          onChange={(event) =>
            onFormChange({ ...form, repo_full_name: event.target.value })
          }
          placeholder={repoPlaceholder}
        />
      </Field>

      <Field label={patMethodLabel(gitProvider)}>
        <Input
          type="password"
          required
          autoComplete="off"
          value={token}
          onChange={(event) => onTokenChange(event.target.value)}
          placeholder={
            gitProvider === "github"
              ? "ghp_..."
              : gitProvider === "gitlab"
                ? "glpat-..."
                : undefined
          }
        />
      </Field>
    </>
  )
}
