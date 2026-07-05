import { Link } from "@tanstack/react-router"
import type { ReactNode } from "react"

import type { DashboardSummary } from "@/api/dashboard-types"
import { DataPanel } from "@/components/patterns/data-panel"
import {
  DEFAULT_ANALYTICS_SEARCH,
  DEFAULT_REVIEWS_SEARCH,
  DEFAULT_USAGE_SEARCH,
} from "@/lib/pagination"
import { cn } from "@/lib/utils"

const ANALYTICS_LABELS: Record<string, string> = {
  ai_review_coverage: "AI review coverage",
  helpful_rate: "Helpful rate",
  applied_or_fixed_findings_rate: "Applied or fixed",
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

function formatTokens(value: number): string {
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(1)}M`
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toFixed(1)}K`
  }
  return value.toLocaleString()
}

function MetricTile({
  label,
  value,
  hint,
  href,
  search,
  accent,
}: {
  label: string
  value: string
  hint?: string
  href?: string
  search?: Record<string, unknown>
  accent?: "warning" | "danger" | "info"
}) {
  const content = (
    <div
      className={cn(
        "rounded-lg border border-border/70 px-4 py-3",
        accent === "warning" && "border-l-4 border-l-muted-foreground/60",
        accent === "danger" && "border-l-4 border-l-destructive",
        accent === "info" && "border-l-4 border-l-sky-500",
        href && "hover:bg-muted/30 transition-colors",
      )}
    >
      <p className="text-muted-foreground text-[11px] font-semibold tracking-[0.16em] uppercase">
        {label}
      </p>
      <p className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</p>
      {hint ? <p className="text-muted-foreground mt-1 text-xs">{hint}</p> : null}
    </div>
  )

  if (href) {
    return (
      <Link to={href} search={search} className="block">
        {content}
      </Link>
    )
  }

  return content
}

function MetricSection({
  title,
  linkLabel,
  linkTo,
  linkSearch,
  children,
}: {
  title: string
  linkLabel?: string
  linkTo?: string
  linkSearch?: Record<string, unknown>
  children: ReactNode
}) {
  return (
    <section>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium">{title}</h2>
        {linkLabel && linkTo ? (
          <Link
            to={linkTo}
            search={linkSearch}
            className="text-muted-foreground hover:text-foreground text-xs font-medium"
          >
            {linkLabel}
          </Link>
        ) : null}
      </div>
      {children}
    </section>
  )
}

export function DashboardMetrics({
  summary,
  loading,
  error,
}: {
  summary: DashboardSummary | undefined
  loading?: boolean
  error?: boolean
}) {
  const reviews = summary?.reviews
  const byStatus = reviews?.by_status ?? {
    pending: 0,
    running: 0,
    failed: 0,
    completed: 0,
  }
  const analytics = summary?.analytics
  const usage = summary?.usage
  const showReviews = summary?.capabilities.reviews !== false
  const showAnalytics = summary?.capabilities.analytics === true
  const showUsage = summary?.capabilities.usage === true

  const analyticsMetrics =
    analytics?.metrics.filter((metric) => metric.metric_value_num != null) ?? []

  return (
    <DataPanel loading={loading} error={error} className="space-y-6">
      {showReviews ? (
        <MetricSection title="Reviews" linkLabel="View all" linkTo="/reviews" linkSearch={DEFAULT_REVIEWS_SEARCH}>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <MetricTile
              label="Total"
              value={(reviews?.total ?? 0).toLocaleString()}
              href="/reviews"
              search={DEFAULT_REVIEWS_SEARCH}
            />
            <MetricTile
              label="Pending"
              value={byStatus.pending.toLocaleString()}
              href={byStatus.pending > 0 ? "/reviews" : undefined}
              search={
                byStatus.pending > 0
                  ? { ...DEFAULT_REVIEWS_SEARCH, status: "pending" }
                  : undefined
              }
              accent={byStatus.pending > 0 ? "warning" : undefined}
            />
            <MetricTile
              label="Running"
              value={byStatus.running.toLocaleString()}
              href={byStatus.running > 0 ? "/reviews" : undefined}
              search={
                byStatus.running > 0
                  ? { ...DEFAULT_REVIEWS_SEARCH, status: "running" }
                  : undefined
              }
              accent={byStatus.running > 0 ? "info" : undefined}
            />
            <MetricTile
              label="Failed"
              value={byStatus.failed.toLocaleString()}
              href={byStatus.failed > 0 ? "/reviews" : undefined}
              search={
                byStatus.failed > 0
                  ? { ...DEFAULT_REVIEWS_SEARCH, status: "failed" }
                  : undefined
              }
              accent={byStatus.failed > 0 ? "danger" : undefined}
            />
            <MetricTile
              label="Completed"
              value={byStatus.completed.toLocaleString()}
              href={byStatus.completed > 0 ? "/reviews" : undefined}
              search={
                byStatus.completed > 0
                  ? { ...DEFAULT_REVIEWS_SEARCH, status: "completed" }
                  : undefined
              }
            />
          </div>
        </MetricSection>
      ) : null}

      {showAnalytics && analyticsMetrics.length > 0 ? (
        <MetricSection
          title="Analytics"
          linkLabel="View analytics"
          linkTo="/analytics"
          linkSearch={
            analytics?.scope === "team" && analytics.team_id
              ? {
                  ...DEFAULT_ANALYTICS_SEARCH,
                  scope: "team",
                  team_id: analytics.team_id,
                }
              : DEFAULT_ANALYTICS_SEARCH
          }
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {analyticsMetrics.map((metric) => (
              <MetricTile
                key={metric.metric_key}
                label={ANALYTICS_LABELS[metric.metric_key] ?? metric.metric_key}
                value={formatPercent(metric.metric_value_num as number)}
                hint="7-day rolling median"
              />
            ))}
          </div>
        </MetricSection>
      ) : null}

      {showUsage && usage ? (
        <MetricSection
          title="Usage"
          linkLabel="View usage"
          linkTo="/usage"
          linkSearch={DEFAULT_USAGE_SEARCH}
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricTile
              label="Total tokens"
              value={formatTokens(usage.total_tokens)}
              hint="Last 30 days"
            />
            <MetricTile
              label="LLM calls"
              value={usage.llm_call_count.toLocaleString()}
              hint="Last 30 days"
            />
            <MetricTile
              label="Reviews"
              value={usage.review_count.toLocaleString()}
              hint="Last 30 days"
            />
          </div>
        </MetricSection>
      ) : null}
    </DataPanel>
  )
}
