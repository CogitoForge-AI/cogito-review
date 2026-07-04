---
title: Support matrix
order: 1
---

# Support matrix

This page summarizes what the current repository explicitly supports and what should still be treated as draft, partial, or forward-looking.

## Git providers

| Area | Status |
| --- | --- |
| GitHub | Implemented |
| GitLab | Implemented (OAuth team connection; OAuth or PAT when adding repositories) |
| Azure DevOps | Implemented (Entra OAuth team connection; OAuth or PAT when adding repositories) |
| Bitbucket Cloud | Implemented |
| Bitbucket Data Center | Implemented |

## Identity and browser authentication

| Area | Status |
| --- | --- |
| Local bootstrap admin login | Implemented |
| OIDC SSO | Implemented |
| SAML 2.0 SSO | Implemented |
| Multiple IdPs per organization | Not implemented |
| SCIM provisioning | Not implemented |
| Group-to-role synchronization | Not implemented |

## LLM provider model

| Area | Status |
| --- | --- |
| OpenAI-compatible endpoint profiles | Implemented |
| Organization default provider | Implemented |
| Repository-level provider override | Implemented |
| Vendor-specific advanced SDK features | Not modeled directly |

## Deployment and runtime

| Area | Status |
| --- | --- |
| Docker Compose deployment | Implemented |
| Docker runtime provider | Implemented |
| One-shot agent container execution | Implemented |
| Kubernetes manifests and CRDs | Implemented |
| Kubernetes operator | Implemented |
| Kubernetes runtime provider and `CogitoReviewRun` execution | Implemented |
| Podman-first repository workflow | Not explicitly implemented |

## Authorization and administration

| Area | Status |
| --- | --- |
| Action-based RBAC | Implemented |
| Team-scoped repository and review access | Implemented |
| Runtime-editable team permission matrix | Implemented |
| Single-organization deployment assumption | Current product model |

## Observability

| Area | Status |
| --- | --- |
| Prometheus metrics for API | Implemented |
| Prometheus metrics for worker | Implemented |
| Prometheus metrics for operator | Implemented |
| Prometheus metrics for short-lived agent containers | Not implemented |

## Important limitations to communicate clearly

- The product is pre-1.0 and under active development.
- Docker Compose remains the simplest path for local development and small self-hosted setups.
- Kubernetes mode is supported through `deploy/k8s/`, but cluster operators should still validate ingress, secrets, and external database connectivity for their environment.
- The product behaves as a single-organization deployment with teams as the main collaboration boundary.
