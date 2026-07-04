-- migrate:up

ALTER TABLE reviews
  ADD COLUMN response_body TEXT;

-- migrate:down

ALTER TABLE reviews
  DROP COLUMN IF EXISTS response_body;
