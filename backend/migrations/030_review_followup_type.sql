-- migrate:up
-- Follow-up reviews link back to the AI comment that started the thread.
-- Rate limiting per thread is deferred; see comment_followup_handler docstring.

ALTER TABLE reviews
  ADD COLUMN review_type TEXT NOT NULL DEFAULT 'full_review'
    CHECK (review_type IN ('full_review', 'followup'));

ALTER TABLE reviews
  ADD COLUMN parent_review_id UUID REFERENCES reviews(id) ON DELETE SET NULL,
  ADD COLUMN comment_artifact_id UUID REFERENCES review_comment_artifacts(id) ON DELETE SET NULL,
  ADD COLUMN review_finding_id UUID REFERENCES review_findings(id) ON DELETE SET NULL,
  ADD COLUMN comment_kind TEXT CHECK (comment_kind IN ('inline', 'summary')),
  ADD COLUMN thread_root_remote_comment_id TEXT,
  ADD COLUMN trigger_remote_comment_id TEXT,
  ADD COLUMN trigger_body TEXT,
  ADD COLUMN trigger_actor_login TEXT,
  ADD COLUMN response_remote_comment_id TEXT;

DROP INDEX IF EXISTS idx_reviews_repo_pr_sha;

CREATE UNIQUE INDEX idx_reviews_repo_pr_sha_full
  ON reviews (repo_full_name, pr_number, head_sha)
  WHERE review_type = 'full_review';

CREATE UNIQUE INDEX idx_reviews_followup_trigger
  ON reviews (trigger_remote_comment_id)
  WHERE review_type = 'followup' AND trigger_remote_comment_id IS NOT NULL;

CREATE INDEX idx_reviews_parent_review_id
  ON reviews (parent_review_id)
  WHERE review_type = 'followup';

CREATE INDEX idx_reviews_comment_artifact_id
  ON reviews (comment_artifact_id)
  WHERE review_type = 'followup';

ALTER TABLE reviews ADD CONSTRAINT reviews_followup_requires_artifact
  CHECK (
    review_type = 'full_review'
    OR comment_artifact_id IS NOT NULL
  );

-- migrate:down
ALTER TABLE reviews DROP CONSTRAINT IF EXISTS reviews_followup_requires_artifact;

DROP INDEX IF EXISTS idx_reviews_comment_artifact_id;
DROP INDEX IF EXISTS idx_reviews_parent_review_id;
DROP INDEX IF EXISTS idx_reviews_followup_trigger;
DROP INDEX IF EXISTS idx_reviews_repo_pr_sha_full;

CREATE UNIQUE INDEX idx_reviews_repo_pr_sha
  ON reviews (repo_full_name, pr_number, head_sha);

ALTER TABLE reviews
  DROP COLUMN IF EXISTS response_remote_comment_id,
  DROP COLUMN IF EXISTS trigger_actor_login,
  DROP COLUMN IF EXISTS trigger_body,
  DROP COLUMN IF EXISTS trigger_remote_comment_id,
  DROP COLUMN IF EXISTS thread_root_remote_comment_id,
  DROP COLUMN IF EXISTS comment_kind,
  DROP COLUMN IF EXISTS review_finding_id,
  DROP COLUMN IF EXISTS comment_artifact_id,
  DROP COLUMN IF EXISTS parent_review_id,
  DROP COLUMN IF EXISTS review_type;
