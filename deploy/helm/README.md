# Helm deployment

Install Cogito Review with the Helm chart in `cogito-review/`.

This chart mirrors the manifests under `deploy/k8s/` and installs PostgreSQL (StatefulSet), Redis, the Operator, API, worker, and migration hooks.

## Prerequisites

- Kubernetes 1.28+
- `kubectl` configured for your cluster
- Helm 3.10+

## Quick start

```bash
cp deploy/helm/values-secrets.example.yaml deploy/helm/values-secrets.yaml
# Edit secrets and optional postgres.password

./deploy/helm/deploy.sh
```

Or manually:

```bash
helm upgrade --install cogito-review deploy/helm/cogito-review \
  -f deploy/helm/cogito-review/values.yaml \
  -f deploy/helm/values-secrets.yaml \
  --wait --timeout 10m
```

## Configuration

| File | Purpose |
|------|---------|
| `cogito-review/values.yaml` | Default chart values (images, replicas, postgres, redis) |
| `values-secrets.example.yaml` | Template for callback/session/encryption secrets |
| `cogito-review/values-local.yaml` | Kind overrides (`pullPolicy: Never`, `tag: local`) |

Pin production image tags in `cogito-review/values.yaml`:

```yaml
images:
  app:
    tag: "0.1.0"
  agent:
    tag: "0.1.0"
  operator:
    tag: "0.1.0"
```

## Local development (kind)

```bash
./scripts/kind-local-test.sh
```

## Useful commands

```bash
# Render templates locally
helm template cogito-review deploy/helm/cogito-review -f deploy/helm/cogito-review/values.yaml

# Upgrade after value changes
helm upgrade cogito-review deploy/helm/cogito-review -f deploy/helm/values-secrets.yaml

# Uninstall
helm uninstall cogito-review
```

## CRD sync

CRDs live in `cogito-review/crds/`. Helm installs them on first install. After changing Go API types:

```bash
cd operator && make manifests
cp config/crd/bases/*.yaml ../deploy/helm/cogito-review/crds/
cp config/crd/bases/*.yaml ../deploy/k8s/crd/
```

Note: Helm does not upgrade CRDs on `helm upgrade` by default. Apply CRD changes manually when schemas change.
