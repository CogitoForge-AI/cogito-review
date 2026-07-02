---
title: Observability
order: 1
---

# Observability

Cogito Review exposes Prometheus-compatible operational metrics for self-hosted deployments.

This site page covers infrastructure-facing metrics, not product analytics shown inside the application.

## Exposed metrics endpoints

| Component | Port | Path | Notes |
| --- | --- | --- | --- |
| API | `9090` | `/metrics` | Main application HTTP API still runs on `8000` |
| Worker | `9090` | `/metrics` | Background Celery process |
| Operator | `8080` | `/metrics` | HTTP by default, with health probes on `8081` |

Agent review containers do not expose metrics in the current release.

## Security guidance

- Keep metrics on internal network paths.
- Do not route `/metrics` through the application ingress.
- In Docker Compose, metrics stay inside the internal network by default.
- In Kubernetes, scrape through cluster-internal service discovery and apply network restrictions if needed.

Metrics endpoints are unauthenticated and should be treated as internal operations surfaces.

## Main configuration knobs

Environment variables use the `COGITO_REVIEW_` prefix:

- `METRICS_ENABLED`
- `METRICS_BIND_HOST`
- `METRICS_BIND_PORT`

Operator metrics are controlled through deployment flags such as:

- `--metrics-bind-address=:8080`
- `--metrics-secure=false`

## Representative metrics

### API metrics

- `cogito_http_requests_total`
- `cogito_http_request_duration_seconds`
- `cogito_webhook_events_total`

### Worker metrics

- `cogito_celery_tasks_total`
- `cogito_celery_task_duration_seconds`
- `cogito_review_dispatch_total`
- `cogito_review_dispatch_errors_total`

### Operator metrics

The operator currently relies on controller-runtime metrics such as:

- `controller_runtime_reconcile_total`
- `workqueue_depth`
- `workqueue_adds_total`

## What is intentionally out of scope today

- agent container metrics
- bundled Prometheus or Grafana
- built-in alerting rules
- `ServiceMonitor` or `PrometheusRule` resources
- database or Redis exporter packaging

## Positioning note

Observability support is stronger for the long-running API, worker, and operator processes than for the short-lived agent containers. Plan your monitoring expectations accordingly.
