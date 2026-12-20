---
title: Oracle Cloud VMs are retired and no longer in the cluster
author: Quinn
date: 2026-12-20
branch: main
id: l-10c2745e
scope: repo
status: active
src: agent
touches:
  - ".github/agents/homelab-ops.agent.md"
  - ".github/copilot-instructions.md"
  - ".github/skills/homelab-troubleshooting/SKILL.md"
  - AGENT_CONTEXT.md
  - README.md
  - apps/base/metallb-system/AI_CONTEXT.md
  - apps/base/metallb-system/README.md
  - apps/base/metrics-server/AI_CONTEXT.md
  - apps/base/metrics-server/README.md
  - apps/base/prometheus/AI_CONTEXT.md
---

## Decided
- Documented across repository context, skills, and network guides that Oracle Cloud VMs (`oracle-wireguard`, `oracle-groupmebot`) and the cluster WireGuard mesh (`10.49.104.0/24`) are retired and no longer part of the Kubernetes cluster.
- Active cluster topology consists solely of two local bare-metal nodes on the home LAN: `orangepi6plus` (control plane, ARM64, `192.168.8.236`) and `quinn-hpprobook430g6` (worker, x86_64, `192.168.8.162`).
- Kept existing `NotIn: [oracle-wireguard, oracle-groupmebot]` node-affinity rules in manifests as harmless leftovers rather than churning stable system patches, while documenting that those nodes no longer exist.

## Tried and ruled out
- Treating Oracle VM `NotReady` or WireGuard `wg0` (`10.49.104.1`, `10.49.104.4`) checks as active troubleshooting steps or Prometheus static scrape targets: those nodes are decommissioned and `10.49.104.1:9100` was already removed from `apps/base/prometheus/helm-release.yaml`.

## Watch out
- Do not edit historical health receipts such as `docs/CLUSTER_HEALTH_2026-10-13.md` when updating active cluster architecture documentation.
- In the code: `AGENT_CONTEXT.md`, `README.md`, `.github/agents/homelab-ops.agent.md`, `.github/copilot-instructions.md`, `.github/skills/homelab-troubleshooting/SKILL.md`, `docs/NETWORK.md`, `docs/NETWORK_TROUBLESHOOTING.md`, `docs/GROWTH_OS_INFRASTRUCTURE.md`, `apps/base/metallb-system/AI_CONTEXT.md`, `apps/base/metrics-server/AI_CONTEXT.md`, and `apps/base/prometheus/AI_CONTEXT.md`.
