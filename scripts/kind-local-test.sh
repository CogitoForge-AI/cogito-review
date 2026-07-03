#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HELM_DIR="${ROOT}/deploy/helm"
CLUSTER_NAME="${KIND_CLUSTER_NAME:-cogito-review}"
IMAGE_TAG="${IMAGE_TAG:-local}"

export DOCKER_BUILDKIT=1

echo "==> Building images (tag=${IMAGE_TAG})..."
docker build -f "${ROOT}/Dockerfile" -t "ghcr.io/cogitoforge-ai/cogito-review:${IMAGE_TAG}" "${ROOT}"
docker build -f "${ROOT}/agent/Dockerfile" -t "ghcr.io/cogitoforge-ai/cogito-review-agent:${IMAGE_TAG}" "${ROOT}"
docker build -f "${ROOT}/operator/Dockerfile" -t "ghcr.io/cogitoforge-ai/cogito-review-operator:${IMAGE_TAG}" "${ROOT}/operator"

if kind get clusters 2>/dev/null | grep -qx "${CLUSTER_NAME}"; then
  echo "==> Kind cluster '${CLUSTER_NAME}' already exists"
else
  echo "==> Creating kind cluster '${CLUSTER_NAME}'..."
  kind create cluster --name "${CLUSTER_NAME}"
fi

echo "==> Loading images into kind..."
kind load docker-image "ghcr.io/cogitoforge-ai/cogito-review:${IMAGE_TAG}" --name "${CLUSTER_NAME}"
kind load docker-image "ghcr.io/cogitoforge-ai/cogito-review-agent:${IMAGE_TAG}" --name "${CLUSTER_NAME}"
kind load docker-image "ghcr.io/cogitoforge-ai/cogito-review-operator:${IMAGE_TAG}" --name "${CLUSTER_NAME}"

echo "==> Deploying with Helm..."
LOCAL_IMAGES=true \
APP_IMAGE_TAG="${IMAGE_TAG}" \
AGENT_IMAGE_TAG="${IMAGE_TAG}" \
OPERATOR_IMAGE_TAG="${IMAGE_TAG}" \
"${HELM_DIR}/deploy.sh"

echo ""
echo "==> Access the API:"
echo "  kubectl port-forward -n cogito-review svc/cogito-review-api 8000:8000"
echo "  open http://localhost:8000"
