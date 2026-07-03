-- migrate:up
CREATE INDEX IF NOT EXISTS idx_review_metrics_analytics_trend
  ON review_metrics_analytics (metric_key, granularity, dimension_key, window_end DESC);

CREATE INDEX IF NOT EXISTS idx_review_metrics_analytics_trend_provider
  ON review_metrics_analytics (provider, metric_key, granularity, dimension_key, window_end DESC)
  WHERE granularity IN ('day', 'rolling_7d');

-- migrate:down
DROP INDEX IF EXISTS idx_review_metrics_analytics_trend_provider;
DROP INDEX IF EXISTS idx_review_metrics_analytics_trend;
