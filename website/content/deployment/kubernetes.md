---
title: Kubernetes direction
order: 2
---

# Kubernetes direction

Kubernetes matters to the Cogito Review architecture, but it is not the production-default path in the current repository.

> **Warning:** Treat Kubernetes support as an in-progress integration path. The repository contains CRDs, manifests, runtime abstractions, and an operator codebase, but the end-to-end execution path is still documented as incomplete compared with Docker.

## Intended goals

The Kubernetes direction is designed to provide:

- operator-managed installation
- Kubernetes-native review execution
- CRD-backed runtime intent
- platform-friendly scaling and scheduling controls
- better alignment with GitOps and cluster-native operations

## Major components

### Operator

The operator is responsible for Kubernetes-native installation and runtime orchestration, including:

- reconciling the root installation
- creating and updating workloads such as API, worker, and migration jobs
- managing runtime policy resources
- creating and tracking agent jobs indirectly through review execution resources

### Runtime adapter

In the Kubernetes model, the worker should submit a backend-neutral execution request that is translated into Kubernetes-facing execution data instead of directly running a container itself.

### Execution CRDs

The architecture expects execution intent to be represented through custom resources such as `CogitoReviewRun`, with the operator reconciling the actual Kubernetes jobs and supporting resources.

## What already exists

The repository already contains:

- Kubernetes manifests under `deploy/k8s/`
- CRDs for installation, runtime policy, scaling policy, and review runs
- operator source code under `operator/`
- runtime schema and translation code in shared packages

## What is not ready to overstate

Current docs and source-level maturity notes still flag important gaps:

- Kubernetes execution is not equivalent in maturity to Docker execution
- the runtime abstraction is still evolving
- some behavior is architectural direction rather than fully finished product behavior

## Recommended positioning today

Use Kubernetes content on this site to explain:

- the target architecture
- the role of the operator
- how the runtime model is intended to evolve

Do not use it to promise a fully validated first deployment path unless you have verified your own fork or internal branch independently.
