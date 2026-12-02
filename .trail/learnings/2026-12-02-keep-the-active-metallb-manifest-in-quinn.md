---
title: Keep the active MetalLB manifest in Git so Flux can reconcile during GitHub raw outages
author: Quinn
date: 2026-12-02
branch: main
id: l-ae175588
scope: repo
status: active
src: agent
touches:
  - ".github/copilot-instructions.md"
  - AGENTS.md
  - apps/base/alloy/helm-release.yaml
  - apps/base/homepage/manifests.yaml
  - apps/base/loki/loki-deployment.yaml
  - apps/base/postgres/postgres-exporter.yaml
  - apps/base/prometheus/helm-release.yaml
  - apps/base/metallb-system/kustomization.yaml
---

## Decided
Vendor the official versioned native MetalLB manifest alongside the existing Kustomize patches. The Flux GitRepository source could fetch main while the separate raw GitHub manifest request failed and made the entire apps Kustomization unbuildable.
## Tried and ruled out
A healthy GitRepository and serving Pods did not establish that Flux could apply another revision. The app build failed before it could apply changes, while the source artifact remained Ready. Flux reconciled the local manifest without relying on a remote download during build.
## Watch out
In the code: apps/base/metallb-system/kustomization.yaml links to the upstream tag and loads metallb-native.yaml from the same directory. Replace it with the official native artifact at the next release. Verify the L2 speaker arguments and authenticated HTTPS scrape patches still render, check acquisition of the ingress IP, and check all Prometheus targets.
