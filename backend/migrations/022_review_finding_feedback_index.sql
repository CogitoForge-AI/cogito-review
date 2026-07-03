-- migrate:up
CREATE INDEX IF NOT EXISTS idx_review_engagement_events_review_finding_feedback
  ON review_engagement_events (
    review_id,
    review_finding_id,
    event_at DESC,
    created_at DESC
  )
  WHERE event_type = 'feedback_classified'
    AND review_finding_id IS NOT NULL;

-- migrate:down
DROP INDEX IF EXISTS idx_review_engagement_events_review_finding_feedback;
