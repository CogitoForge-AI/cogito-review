import {
  BarChart3,
  Bot,
  Building2,
  Cpu,
  GitBranch,
  Info,
  Server,
} from "lucide-react"
import { useMemo, useState } from "react"
import { toast } from "sonner"

import type {
  SystemGithubAppUpdate,
  SystemSettings,
  SystemSettingsUpdate,
} from "@/api/system-settings-types"
import { InfrastructurePanel } from "@/components/settings/system/InfrastructurePanel"
import {
  SettingsField,
  SettingsFieldGrid,
  SystemSectionCard,
} from "@/components/settings/system/SystemSectionCard"
import {
  type SystemSectionId,
  type SystemSectionNavItem,
  SystemSectionNav,
} from "@/components/settings/system/SystemSectionNav"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import {
  useUpdateGithubAppSettings,
  useUpdateSystemSettings,
} from "@/hooks/use-system-settings"
import { cn } from "@/lib/utils"

const LOG_LEVELS = ["DEBUG", "INFO", "WARN", "ERROR"] as const

const SECTIONS: SystemSectionNavItem[] = [
  {
    id: "general",
    label: "General",
    icon: Building2,
    description: "Organization name and public URLs",
  },
  {
    id: "review",
    label: "Review",
    icon: Bot,
    description: "Agent behavior and prompts",
  },
  {
    id: "analytics",
    label: "Analytics",
    icon: BarChart3,
    description: "Rollups and dashboard limits",
  },
  {
    id: "runtime",
    label: "Runtime",
    icon: Cpu,
    description: "Workers, agents, and CORS",
  },
  {
    id: "github",
    label: "GitHub App",
    icon: GitBranch,
    description: "App credentials for GitHub.com",
  },
  {
    id: "infrastructure",
    label: "Infrastructure",
    icon: Server,
    description: "Read-only deploy config",
  },
]

type SystemSettingsEditorProps = {
  data: SystemSettings
  canUpdate: boolean
}

export function SystemSettingsEditor({
  data,
  canUpdate,
}: SystemSettingsEditorProps) {
  const update = useUpdateSystemSettings()
  const updateGithub = useUpdateGithubAppSettings()
  const [activeSection, setActiveSection] = useState<SystemSectionId>("general")

  const [general, setGeneral] = useState(data.general)
  const [review, setReview] = useState(data.review)
  const [analytics, setAnalytics] = useState(data.analytics)
  const [runtime, setRuntime] = useState(data.runtime_limits)
  const [application, setApplication] = useState({
    ...data.application,
    cors_origins_text: data.application.cors_origins.join("\n"),
  })
  const [github, setGithub] = useState({
    github_app_id: data.github_app.github_app_id,
    github_app_slug: data.github_app.github_app_slug,
    github_app_private_key: "",
    github_app_webhook_secret: "",
  })

  const updatedLabel = useMemo(() => {
    try {
      return new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(data.updated_at))
    } catch {
      return data.updated_at
    }
  }, [data.updated_at])

  const showMainSave =
    canUpdate && activeSection !== "github" && activeSection !== "infrastructure"

  async function saveMainSettings() {
    const payload: SystemSettingsUpdate = {
      organization_name: general.organization_name,
      frontend_url: general.frontend_url,
      public_api_url: general.public_api_url,
      session_ttl_seconds: general.session_ttl_seconds,
      review_timeout_seconds: review.review_timeout_seconds,
      opencode_agent: review.opencode_agent,
      opencode_log_level: review.opencode_log_level,
      default_system_prompt: review.default_system_prompt,
      stale_review_grace_seconds: review.stale_review_grace_seconds,
      analytics_rolling_days: analytics.analytics_rolling_days,
      analytics_low_sample_threshold: analytics.analytics_low_sample_threshold,
      analytics_backfill_days: analytics.analytics_backfill_days,
      analytics_rollup_interval_seconds: analytics.analytics_rollup_interval_seconds,
      usage_rollup_window_days: analytics.usage_rollup_window_days,
      usage_rollup_interval_seconds: analytics.usage_rollup_interval_seconds,
      agent_mem_limit: runtime.agent_mem_limit,
      agent_cpus: runtime.agent_cpus,
      worker_concurrency: runtime.worker_concurrency,
      agent_image: runtime.agent_image,
      cors_origins: application.cors_origins_text
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
      recent_review_limit: application.recent_review_limit,
    }
    try {
      await update.mutateAsync(payload)
      toast.success("System settings saved")
    } catch {
      toast.error("Could not save system settings")
    }
  }

  async function saveGithubApp() {
    const payload: SystemGithubAppUpdate = {
      github_app_id: github.github_app_id,
      github_app_slug: github.github_app_slug,
      github_app_private_key: github.github_app_private_key || undefined,
      github_app_webhook_secret: github.github_app_webhook_secret || undefined,
    }
    try {
      await updateGithub.mutateAsync(payload)
      setGithub((current) => ({
        ...current,
        github_app_private_key: "",
        github_app_webhook_secret: "",
      }))
      toast.success("GitHub App settings saved")
    } catch {
      toast.error("Could not save GitHub App settings")
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <div className="bg-muted/40 flex flex-col gap-3 rounded-lg border px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-sm font-medium">{general.organization_name}</p>
          <p className="text-muted-foreground text-xs">
            Last updated {updatedLabel}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="font-normal">
            {data.infrastructure.runtime_provider} runtime
          </Badge>
          <Badge
            variant={data.github_app.configured ? "default" : "secondary"}
            className="font-normal"
          >
            GitHub App {data.github_app.configured ? "configured" : "not set"}
          </Badge>
          {!canUpdate ? (
            <Badge variant="secondary" className="font-normal">
              Read only
            </Badge>
          ) : null}
        </div>
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <aside className="lg:w-56 lg:shrink-0">
          <div className="lg:sticky lg:top-4">
            <SystemSectionNav
              items={SECTIONS}
              active={activeSection}
              onChange={setActiveSection}
            />
          </div>
        </aside>

        <div className="min-w-0 flex-1 space-y-4">
          {activeSection === "general" ? (
            <SystemSectionCard
              icon={Building2}
              title="General"
              description="Public URLs and session lifetime used for OAuth redirects, install flows, and browser sessions."
            >
              <SettingsFieldGrid>
                <SettingsField label="Organization name" className="sm:col-span-2">
                  <Input
                    value={general.organization_name}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setGeneral({ ...general, organization_name: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsField
                  label="Frontend URL"
                  hint="Browser origin for post-login and install redirects."
                >
                  <Input
                    value={general.frontend_url}
                    disabled={!canUpdate}
                    placeholder="https://review.example.com"
                    onChange={(e) =>
                      setGeneral({ ...general, frontend_url: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsField
                  label="Public API URL"
                  hint="Optional. Leave empty to derive from the agent callback URL."
                >
                  <Input
                    value={general.public_api_url}
                    disabled={!canUpdate}
                    placeholder="https://api.review.example.com"
                    onChange={(e) =>
                      setGeneral({ ...general, public_api_url: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsField
                  label="Session TTL"
                  hint="How long signed-in sessions remain valid (seconds)."
                >
                  <Input
                    type="number"
                    min={60}
                    value={general.session_ttl_seconds}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setGeneral({
                        ...general,
                        session_ttl_seconds: Number(e.target.value),
                      })
                    }
                  />
                </SettingsField>
              </SettingsFieldGrid>
            </SystemSectionCard>
          ) : null}

          {activeSection === "review" ? (
            <SystemSectionCard
              icon={Bot}
              title="Review"
              description="Controls how review agents run and how organization-level prompts are merged with repository prompts."
            >
              <SettingsFieldGrid>
                <SettingsField label="Review timeout (seconds)">
                  <Input
                    type="number"
                    min={60}
                    value={review.review_timeout_seconds}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setReview({
                        ...review,
                        review_timeout_seconds: Number(e.target.value),
                      })
                    }
                  />
                </SettingsField>
                <SettingsField label="Stale review grace (seconds)">
                  <Input
                    type="number"
                    min={0}
                    value={review.stale_review_grace_seconds}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setReview({
                        ...review,
                        stale_review_grace_seconds: Number(e.target.value),
                      })
                    }
                  />
                </SettingsField>
                <SettingsField label="OpenCode agent">
                  <Input
                    value={review.opencode_agent}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setReview({ ...review, opencode_agent: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsField label="OpenCode log level">
                  <Select
                    value={review.opencode_log_level}
                    disabled={!canUpdate}
                    onValueChange={(value) =>
                      setReview({ ...review, opencode_log_level: value })
                    }
                  >
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent position="popper">
                      {LOG_LEVELS.map((level) => (
                        <SelectItem key={level} value={level}>
                          {level}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </SettingsField>
              </SettingsFieldGrid>
              <div className="mt-4">
                <SettingsField
                  label="Default system prompt"
                  hint="Prepended to the built-in reviewer prompt and merged with each repository's system prompt."
                >
                  <Textarea
                    rows={8}
                    className="font-mono text-xs leading-relaxed"
                    value={review.default_system_prompt}
                    disabled={!canUpdate}
                    placeholder="Optional organization-wide review instructions…"
                    onChange={(e) =>
                      setReview({
                        ...review,
                        default_system_prompt: e.target.value,
                      })
                    }
                  />
                </SettingsField>
              </div>
            </SystemSectionCard>
          ) : null}

          {activeSection === "analytics" ? (
            <SystemSectionCard
              icon={BarChart3}
              title="Analytics"
              description="Windows and thresholds for review analytics rollups and dashboard usage summaries."
            >
              <SettingsFieldGrid>
                <NumberInput
                  label="Rolling window (days)"
                  value={analytics.analytics_rolling_days}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({ ...analytics, analytics_rolling_days: value })
                  }
                />
                <NumberInput
                  label="Low sample threshold"
                  value={analytics.analytics_low_sample_threshold}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({
                      ...analytics,
                      analytics_low_sample_threshold: value,
                    })
                  }
                />
                <NumberInput
                  label="Backfill days"
                  value={analytics.analytics_backfill_days}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({ ...analytics, analytics_backfill_days: value })
                  }
                />
                <NumberInput
                  label="Rollup interval (seconds)"
                  value={analytics.analytics_rollup_interval_seconds}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({
                      ...analytics,
                      analytics_rollup_interval_seconds: value,
                    })
                  }
                />
                <NumberInput
                  label="Usage window (days)"
                  value={analytics.usage_rollup_window_days}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({ ...analytics, usage_rollup_window_days: value })
                  }
                />
                <NumberInput
                  label="Usage rollup interval (seconds)"
                  value={analytics.usage_rollup_interval_seconds}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setAnalytics({
                      ...analytics,
                      usage_rollup_interval_seconds: value,
                    })
                  }
                />
                <NumberInput
                  label="Recent reviews on dashboard"
                  value={application.recent_review_limit}
                  disabled={!canUpdate}
                  onChange={(value) =>
                    setApplication({ ...application, recent_review_limit: value })
                  }
                />
              </SettingsFieldGrid>
            </SystemSectionCard>
          ) : null}

          {activeSection === "runtime" ? (
            <>
              <div className="bg-muted/50 flex gap-3 rounded-lg border px-4 py-3 text-sm">
                <Info className="text-muted-foreground mt-0.5 size-4 shrink-0" />
                <p className="text-muted-foreground leading-relaxed">
                  Changes to <span className="text-foreground">CORS origins</span>{" "}
                  or <span className="text-foreground">worker concurrency</span>{" "}
                  require restarting the API and worker. Review runtime fields apply
                  on the next job.
                </p>
              </div>
              <SystemSectionCard
                icon={Cpu}
                title="Runtime limits"
                description="Resources for spawned review agents and Celery worker parallelism."
              >
                <SettingsField
                  label="Agent image"
                  hint="Container image used when the worker spawns review agents."
                  className="mb-4"
                >
                  <Input
                    value={runtime.agent_image}
                    disabled={!canUpdate}
                    className="font-mono text-xs"
                    onChange={(e) =>
                      setRuntime({ ...runtime, agent_image: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsFieldGrid>
                  <SettingsField label="Memory limit">
                    <Input
                      value={runtime.agent_mem_limit}
                      disabled={!canUpdate}
                      placeholder="1g"
                      onChange={(e) =>
                        setRuntime({ ...runtime, agent_mem_limit: e.target.value })
                      }
                    />
                  </SettingsField>
                  <SettingsField label="CPU cores">
                    <Input
                      type="number"
                      step="0.1"
                      min={0.1}
                      value={runtime.agent_cpus}
                      disabled={!canUpdate}
                      onChange={(e) =>
                        setRuntime({
                          ...runtime,
                          agent_cpus: Number(e.target.value),
                        })
                      }
                    />
                  </SettingsField>
                  <SettingsField
                    label="Worker concurrency"
                    hint="Requires worker restart."
                  >
                    <Input
                      type="number"
                      min={1}
                      value={runtime.worker_concurrency}
                      disabled={!canUpdate}
                      onChange={(e) =>
                        setRuntime({
                          ...runtime,
                          worker_concurrency: Number(e.target.value),
                        })
                      }
                    />
                  </SettingsField>
                </SettingsFieldGrid>
              </SystemSectionCard>
              <SystemSectionCard
                title="CORS origins"
                description="Allowed browser origins for API requests. Requires API restart."
              >
                <SettingsField
                  label="Origins"
                  hint="One origin per line, including scheme (e.g. https://app.example.com)."
                >
                  <Textarea
                    rows={5}
                    className="font-mono text-xs"
                    value={application.cors_origins_text}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setApplication({
                        ...application,
                        cors_origins_text: e.target.value,
                      })
                    }
                  />
                </SettingsField>
              </SystemSectionCard>
            </>
          ) : null}

          {activeSection === "github" ? (
            <SystemSectionCard
              icon={GitBranch}
              title="GitHub App"
              description="Credentials for GitHub.com App installs, installation tokens, and inbound webhooks."
              action={
                data.github_app.configured ? (
                  <Badge variant="default">Configured</Badge>
                ) : (
                  <Badge variant="secondary">Not configured</Badge>
                )
              }
            >
              <SettingsFieldGrid>
                <SettingsField label="App ID">
                  <Input
                    value={github.github_app_id}
                    disabled={!canUpdate}
                    onChange={(e) =>
                      setGithub({ ...github, github_app_id: e.target.value })
                    }
                  />
                </SettingsField>
                <SettingsField label="App slug">
                  <Input
                    value={github.github_app_slug}
                    disabled={!canUpdate}
                    placeholder="acme-code-review"
                    onChange={(e) =>
                      setGithub({ ...github, github_app_slug: e.target.value })
                    }
                  />
                </SettingsField>
              </SettingsFieldGrid>
              <div className="mt-4 space-y-4">
                <SettingsField
                  label="Private key"
                  hint={
                    data.github_app.private_key_configured
                      ? "A key is stored. Paste a new PEM only when rotating."
                      : "Paste the PEM generated when the GitHub App was created."
                  }
                >
                  <Textarea
                    rows={6}
                    className="font-mono text-xs"
                    disabled={!canUpdate}
                    placeholder={
                      data.github_app.private_key_configured
                        ? "Leave empty to keep the existing key"
                        : "Paste PEM private key"
                    }
                    value={github.github_app_private_key}
                    onChange={(e) =>
                      setGithub({
                        ...github,
                        github_app_private_key: e.target.value,
                      })
                    }
                  />
                </SettingsField>
                <SettingsField
                  label="Webhook secret"
                  hint={
                    data.github_app.webhook_secret_configured
                      ? "A secret is stored. Leave empty to keep it."
                      : "Must match the secret configured on the GitHub App."
                  }
                >
                  <Input
                    type="password"
                    disabled={!canUpdate}
                    autoComplete="off"
                    placeholder={
                      data.github_app.webhook_secret_configured
                        ? "Leave empty to keep existing secret"
                        : "Webhook secret"
                    }
                    value={github.github_app_webhook_secret}
                    onChange={(e) =>
                      setGithub({
                        ...github,
                        github_app_webhook_secret: e.target.value,
                      })
                    }
                  />
                </SettingsField>
              </div>
              {canUpdate ? (
                <div className="mt-6 flex justify-end">
                  <Button
                    type="button"
                    disabled={updateGithub.isPending}
                    onClick={() => void saveGithubApp()}
                  >
                    Save GitHub App
                  </Button>
                </div>
              ) : null}
            </SystemSectionCard>
          ) : null}

          {activeSection === "infrastructure" ? (
            <InfrastructurePanel infrastructure={data.infrastructure} />
          ) : null}

          {showMainSave ? (
            <div
              className={cn(
                "bg-background/95 sticky bottom-0 z-10 flex items-center justify-end gap-3 rounded-lg border px-4 py-3 backdrop-blur supports-backdrop-filter:bg-background/80",
              )}
            >
              <p className="text-muted-foreground mr-auto hidden text-xs sm:block">
                Saves all editable sections except GitHub App credentials.
              </p>
              <Button
                type="button"
                disabled={update.isPending}
                onClick={() => void saveMainSettings()}
              >
                Save changes
              </Button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}

function NumberInput({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string
  value: number
  disabled: boolean
  onChange: (value: number) => void
}) {
  return (
    <SettingsField label={label}>
      <Input
        type="number"
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </SettingsField>
  )
}
