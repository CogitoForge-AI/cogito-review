import { Link } from "@tanstack/react-router"
import { ExternalLink, Loader2, MessageSquareReply } from "lucide-react"

import type { Review } from "@/api/types"
import { MarkdownContent } from "@/components/patterns/markdown-content"
import { StatusBadge } from "@/components/patterns/status-badge"
import { Button } from "@/components/ui/button"
import {
  formatProviderLabel,
  githubPullDiscussionUrl,
  isFollowupReview,
  stripFollowupReplyFooter,
} from "@/lib/review-utils"

function responseFallbackMessage(review: Review): string | null {
  if (review.status === "pending" || review.status === "running") {
    return "Cogito Review is drafting a reply on the pull request…"
  }
  if (review.status === "failed") {
    return review.error_message?.trim() || "The follow-up reply could not be posted."
  }
  if (review.response_remote_comment_id) {
    return "Reply posted on the pull request."
  }
  return "No reply was posted."
}

export function ReviewFollowupPanel({ review }: { review: Review }) {
  if (!isFollowupReview(review)) {
    return null
  }

  const triggerBody = review.trigger_body?.trim() || "—"
  const actor = review.trigger_actor_login?.trim() || "User"
  const responseUrl = githubPullDiscussionUrl(
    review.pr_url,
    review.response_remote_comment_id,
  )
  const threadUrl = githubPullDiscussionUrl(
    review.pr_url,
    review.thread_root_remote_comment_id,
  )
  const isActive = review.status === "pending" || review.status === "running"
  const responseBody = review.response_body?.trim()
    ? stripFollowupReplyFooter(review.response_body.trim())
    : ""
  const fallbackMessage = responseFallbackMessage(review)

  return (
    <section className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">Comment follow-up</h2>
        <StatusBadge status={review.status} />
      </div>

      <div className="border-border/60 flex flex-col gap-4 rounded-lg border p-4">
        {review.parent_review_id ? (
          <p className="text-muted-foreground text-xs">
            Reply in thread from{" "}
            <Link
              to="/reviews/$reviewId"
              params={{ reviewId: review.parent_review_id }}
              className="text-primary hover:underline"
            >
              full review
            </Link>
            {review.comment_kind ? (
              <span> · {review.comment_kind} comment</span>
            ) : null}
          </p>
        ) : null}

        <div className="flex flex-col gap-3">
          <div className="bg-muted/40 rounded-md px-3 py-2.5">
            <p className="text-muted-foreground mb-1 text-[11px] font-medium">
              {actor}
            </p>
            <MarkdownContent content={triggerBody} />
          </div>

          <div className="flex gap-2.5">
            <MessageSquareReply className="text-muted-foreground mt-0.5 size-4 shrink-0" />
            <div className="min-w-0 flex-1">
              <p className="mb-1 text-[11px] font-medium">Cogito Review</p>
              {responseBody ? (
                <div className="bg-muted/20 rounded-md px-3 py-2.5">
                  <MarkdownContent content={responseBody} />
                </div>
              ) : (
                <p className="text-muted-foreground text-sm">{fallbackMessage}</p>
              )}
              {isActive ? (
                <div className="text-muted-foreground mt-2 flex items-center gap-1.5 text-xs">
                  <Loader2 className="size-3.5 animate-spin" />
                  Working…
                </div>
              ) : null}
              {responseUrl ? (
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-3 h-8 gap-1.5 text-xs"
                  asChild
                >
                  <a href={responseUrl} target="_blank" rel="noreferrer">
                    <ExternalLink className="size-3.5" />
                    View reply on {formatProviderLabel(review.provider)}
                  </a>
                </Button>
              ) : null}
            </div>
          </div>
        </div>

        {threadUrl ? (
          <Button variant="ghost" size="sm" className="h-8 self-start text-xs" asChild>
            <a href={threadUrl} target="_blank" rel="noreferrer">
              <ExternalLink className="size-3.5" />
              Open comment thread on PR
            </a>
          </Button>
        ) : null}
      </div>
    </section>
  )
}
