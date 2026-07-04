import { Link } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"

import type { Review } from "@/api/types"
import { ReviewTypeBadge, StatusBadge } from "@/components/patterns/status-badge"
import { isFollowupReview } from "@/lib/review-utils"

export function lastRunAt(review: Review): string {
  const ts = review.completed_at ?? review.started_at
  if (!ts) return "—"
  return new Date(ts).toLocaleString()
}

export function reviewListColumns(options?: {
  includeRepo?: boolean
}): ColumnDef<Review>[] {
  const columns: ColumnDef<Review>[] = [
    {
      accessorKey: "review_type",
      header: "Type",
      cell: ({ row }) => (
        <ReviewTypeBadge reviewType={row.original.review_type} />
      ),
    },
    {
      accessorKey: "pr_number",
      header: "PR #",
      cell: ({ row }) => (
        <Link
          to="/reviews/$reviewId"
          params={{ reviewId: row.original.id }}
          className="font-medium hover:underline"
        >
          #{row.original.pr_number}
        </Link>
      ),
    },
    {
      accessorKey: "pr_title",
      header: "PR name",
      cell: ({ row }) => {
        const review = row.original
        if (isFollowupReview(review)) {
          const preview = review.trigger_body?.trim()
          return (
            <Link
              to="/reviews/$reviewId"
              params={{ reviewId: review.id }}
              className="hover:underline"
              title={preview || undefined}
            >
              <span className="text-muted-foreground line-clamp-1 italic">
                {preview ? `"${preview}"` : "Comment follow-up"}
              </span>
            </Link>
          )
        }
        const title = review.pr_title.trim()
        if (!title) {
          return <span className="text-muted-foreground">—</span>
        }
        return (
          <Link
            to="/reviews/$reviewId"
            params={{ reviewId: review.id }}
            className="hover:underline"
            title={title}
          >
            <span className="line-clamp-1">{title}</span>
          </Link>
        )
      },
    },
  ]

  if (options?.includeRepo) {
    columns.push({
      accessorKey: "repo_full_name",
      header: "Repository",
      cell: ({ row }) => (
        <span className="text-muted-foreground">
          {row.original.repo_full_name}
        </span>
      ),
    })
  }

  columns.push(
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => <StatusBadge status={row.original.status} />,
    },
    {
      id: "last_run",
      header: "Last run",
      cell: ({ row }) => (
        <span className="text-muted-foreground whitespace-nowrap text-xs">
          {lastRunAt(row.original)}
        </span>
      ),
    },
  )

  return columns
}

export function repoReviewColumns(): ColumnDef<Review>[] {
  return [
    {
      accessorKey: "review_type",
      header: "Type",
      cell: ({ row }) => (
        <ReviewTypeBadge reviewType={row.original.review_type} />
      ),
    },
    {
      accessorKey: "pr_number",
      header: "PR #",
      cell: ({ row }) => (
        <Link
          to="/reviews/$reviewId"
          params={{ reviewId: row.original.id }}
          className="font-medium hover:underline"
        >
          #{row.original.pr_number}
        </Link>
      ),
    },
    {
      accessorKey: "pr_title",
      header: "PR name",
      cell: ({ row }) => {
        const review = row.original
        if (isFollowupReview(review)) {
          const preview = review.trigger_body?.trim()
          return (
            <Link
              to="/reviews/$reviewId"
              params={{ reviewId: review.id }}
              className="hover:underline"
            >
              <span className="text-muted-foreground line-clamp-1 italic">
                {preview ? `"${preview}"` : "Comment follow-up"}
              </span>
            </Link>
          )
        }
        const title = review.pr_title.trim()
        if (!title) {
          return <span className="text-muted-foreground">—</span>
        }
        return (
          <Link
            to="/reviews/$reviewId"
            params={{ reviewId: review.id }}
            className="hover:underline"
          >
            <span className="line-clamp-1">{title}</span>
          </Link>
        )
      },
    },
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => <StatusBadge status={row.original.status} />,
    },
    {
      accessorKey: "findings_count",
      header: "Findings",
      cell: ({ row }) => {
        if (isFollowupReview(row.original)) {
          return <span className="text-muted-foreground">—</span>
        }
        const count = row.original.findings_count
        return (
          <span className={count === 0 ? "text-muted-foreground tabular-nums" : "tabular-nums"}>
            {count}
          </span>
        )
      },
    },
    {
      id: "last_run",
      header: "Last run",
      cell: ({ row }) => (
        <span className="text-muted-foreground whitespace-nowrap text-xs">
          {lastRunAt(row.original)}
        </span>
      ),
    },
  ]
}
