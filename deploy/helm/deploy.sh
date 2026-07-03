#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
CHART="${ROOT}/cogito-review"
RELEASE="${HELM_RELEASE:-cogito-review}"
NAMESPACE="${COGITO_NAMESPACE:-cogito-review}"
OPERATOR_NAMESPACE="${COGITO_OPERATOR_NAMESPACE:-cogito-review-system}"
VALUES_FILES=(-f "${CHART}/values.yaml")

if [[ -f "${ROOT}/values-secrets.yaml" ]]; then
  VALUES_FILES+=(-f "${ROOT}/values-secrets.yaml")
elif [[ "${LOCAL_IMAGES:-false}" != "true" ]]; then
  echo "Missing ${ROOT}/values-secrets.yaml." >&2
  echo "Copy deploy/helm/values-secrets.example.yaml to deploy/helm/values-secrets.yaml and edit values." >&2
  exit 1
fi

if [[ "${LOCAL_IMAGES:-false}" == "true" ]]; then
  VALUES_FILES+=(-f "${CHART}/values-local.yaml")
fi

HELM_SET_ARGS=()
if [[ -n "${APP_IMAGE_TAG:-}" ]]; then
  HELM_SET_ARGS+=(--set "images.app.tag=${APP_IMAGE_TAG}")
fi
if [[ -n "${AGENT_IMAGE_TAG:-}" ]]; then
  HELM_SET_ARGS+=(--set "images.agent.tag=${AGENT_IMAGE_TAG}")
fi
if [[ -n "${OPERATOR_IMAGE_TAG:-}" ]]; then
  HELM_SET_ARGS+=(--set "images.operator.tag=${OPERATOR_IMAGE_TAG}")
fi

echo "==> Installing Helm release '${RELEASE}'..."
helm upgrade --install "${RELEASE}" "${CHART}" \
  "${VALUES_FILES[@]}" \
  "${HELM_SET_ARGS[@]}" \
  --wait \
  --timeout 10m

echo "==> Waiting for data stores and workloads..."
kubectl wait --for=condition=ready statefulset/postgres \
  -n "${NAMESPACE}" --timeout=180s
kubectl wait --for=condition=available deployment/redis \
  -n "${NAMESPACE}" --timeout=180s
kubectl wait --for=condition=available deployment/cogito-review-operator \
  -n "${OPERATOR_NAMESPACE}" --timeout=180s
kubectl wait --for=condition=available deployment/cogito-review-api \
  -n "${NAMESPACE}" --timeout=180s
kubectl wait --for=condition=available deployment/cogito-review-worker \
  -n "${NAMESPACE}" --timeout=180s

echo ""
echo "==> Deployment complete."
kubectl get pods -n "${NAMESPACE}"
kubectl get pods -n "${OPERATOR_NAMESPACE}"
helm status "${RELEASE}"
