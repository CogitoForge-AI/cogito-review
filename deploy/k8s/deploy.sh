#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SECRETS_FILE="${ROOT}/secrets.yaml"
LOCAL_IMAGES="${LOCAL_IMAGES:-false}"
APP_IMAGE="${APP_IMAGE:-ghcr.io/cogitoforge-ai/cogito-review:latest}"
AGENT_IMAGE="${AGENT_IMAGE:-ghcr.io/cogitoforge-ai/cogito-review-agent:latest}"
OPERATOR_IMAGE="${OPERATOR_IMAGE:-ghcr.io/cogitoforge-ai/cogito-review-operator:latest}"

if [[ ! -f "${SECRETS_FILE}" ]]; then
  echo "Missing ${SECRETS_FILE}." >&2
  echo "Copy deploy/k8s/04-secrets.example.yaml to deploy/k8s/secrets.yaml and edit values." >&2
  exit 1
fi

apply_manifest() {
  local file="$1"
  if [[ "${LOCAL_IMAGES}" == "true" ]]; then
    sed \
      -e "s|ghcr.io/cogitoforge-ai/cogito-review:latest|${APP_IMAGE}|g" \
      -e "s|ghcr.io/cogitoforge-ai/cogito-review-agent:latest|${AGENT_IMAGE}|g" \
      -e "s|ghcr.io/cogitoforge-ai/cogito-review-operator:latest|${OPERATOR_IMAGE}|g" \
      -e "s|imagePullPolicy: IfNotPresent|imagePullPolicy: Never|g" \
      "${file}" | kubectl apply -f -
  else
    kubectl apply -f "${file}"
  fi
}

rollout_restart_if_present() {
  local namespace="$1"
  local deployment="$2"

  if kubectl get deployment "${deployment}" -n "${namespace}" >/dev/null 2>&1; then
    kubectl rollout restart "deployment/${deployment}" -n "${namespace}"
  fi
}

echo "==> Applying namespaces..."
kubectl apply -f "${ROOT}/01-namespace.yaml"

echo "==> Applying CRDs..."
kubectl apply -f "${ROOT}/crd/"

echo "==> Applying operator..."
apply_manifest "${ROOT}/02-operator.yaml"

echo "==> Applying PostgreSQL and Redis..."
kubectl apply -f "${ROOT}/03-infra-postgres-redis.yaml"

echo "==> Waiting for operator and data stores..."
kubectl wait --for=condition=available deployment/cogito-review-operator \
  -n cogito-review-system --timeout=180s
kubectl wait --for=condition=ready statefulset/postgres \
  -n cogito-review --timeout=180s
kubectl wait --for=condition=available deployment/redis \
  -n cogito-review --timeout=180s

echo "==> Applying application manifests..."
kubectl apply -f "${SECRETS_FILE}"
apply_manifest "${ROOT}/07-configmap.yaml"
kubectl apply -f "${ROOT}/05-app-rbac.yaml"
kubectl apply -f "${ROOT}/06-policies.yaml"

echo "==> Running database migrations..."
kubectl delete job cogito-review-migrate -n cogito-review --ignore-not-found
apply_manifest "${ROOT}/08-migrate-job.yaml"
kubectl wait --for=condition=complete job/cogito-review-migrate \
  -n cogito-review --timeout=300s

echo "==> Applying API and worker..."
apply_manifest "${ROOT}/09-api.yaml"
apply_manifest "${ROOT}/10-worker.yaml"

if [[ "${LOCAL_IMAGES}" == "true" ]]; then
  echo "==> Restarting workloads to pick up rebuilt local images..."
  rollout_restart_if_present "cogito-review-system" "cogito-review-operator"
  rollout_restart_if_present "cogito-review" "cogito-review-api"
  rollout_restart_if_present "cogito-review" "cogito-review-worker"
fi

echo "==> Waiting for application deployments..."
kubectl wait --for=condition=available deployment/cogito-review-api \
  -n cogito-review --timeout=180s
kubectl wait --for=condition=available deployment/cogito-review-worker \
  -n cogito-review --timeout=180s

echo ""
echo "==> Deployment complete."
kubectl get pods -n cogito-review
kubectl get pods -n cogito-review-system
echo ""
echo "Smoke test:"
echo "  kubectl port-forward -n cogito-review svc/cogito-review-api 8000:8000"
echo "  curl -s http://localhost:8000/api/v1/health"
