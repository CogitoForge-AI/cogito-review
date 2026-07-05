import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import { AppShell } from "@/components/layout/AppShell"
import { DashboardMetrics } from "@/components/dashboard/DashboardMetrics"
import { DashboardOnboardingChecklist } from "@/components/dashboard/DashboardOnboardingChecklist"
import { CodeHint, InlineError } from "@/components/patterns/inline-error"
import { useMe } from "@/hooks/use-auth"
import { useDashboard } from "@/hooks/use-dashboard"
import {
  dismissOnboarding,
  isOnboardingDismissed,
} from "@/lib/dashboard-onboarding"

export const Route = createFileRoute("/")({
  component: DashboardPage,
})

function DashboardPage() {
  const me = useMe()
  const dashboard = useDashboard()
  const [dismissedThisSession, setDismissedThisSession] = useState(false)

  const userId = me.data?.user.id
  const userName = me.data?.user.name || me.data?.user.email || "there"
  const summary = dashboard.data
  const loading = dashboard.isPending
  const error = dashboard.isError
  const onboardingDismissed =
    dismissedThisSession || Boolean(userId && isOnboardingDismissed(userId))

  const showOnboarding =
    summary?.capabilities.onboarding === true &&
    !onboardingDismissed &&
    (summary.onboarding.steps.length ?? 0) > 0

  function handleDismissOnboarding() {
    if (!userId) return
    dismissOnboarding(userId)
    setDismissedThisSession(true)
  }

  return (
    <AppShell
      title="Dashboard"
      description={`Welcome back, ${userName}`}
    >
      {error ? (
        <InlineError
          message="Failed to load dashboard. Start backend with"
          hint={<CodeHint>make dev</CodeHint>}
        />
      ) : (
        <div className="mx-auto flex max-w-5xl flex-col gap-4">
          {showOnboarding ? (
            <DashboardOnboardingChecklist
              steps={summary.onboarding.steps}
              onDismiss={handleDismissOnboarding}
            />
          ) : null}

          <DashboardMetrics summary={summary} loading={loading} error={error} />
        </div>
      )}
    </AppShell>
  )
}
