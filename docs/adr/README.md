# Architecture Decision Records (ADRs)

## Why We Use ADRs

Kubernetes manifests tell you **what** is running in the cluster; ADRs record **why** that boundary exists, what alternatives were rejected, what breaks if you violate it, and how we prove it works on bare metal.

In this homelab, every ADR serves three concrete jobs:
1. **Guardrail against drift** — Prevents future changes (human or AI-assisted) from silently undoing security boundaries, GitOps invariants, or hardware-pinned workarounds.
2. **RAM & blast-radius discipline** — Forces trade-offs across two constrained bare-metal nodes (`orangepi6plus` ARM64 + `quinn-hpprobook430g6` x86_64) before writing YAML.
3. **2-minute pre-YAML walkthrough** — Each record is scannable in ~2 minutes so architecture decisions can be reviewed cleanly before touching manifests or walking through a build on video.

---

## ADR Index

| ID | Title | Status | Date | Related Path |
|----|-------|--------|------|--------------|
| [0000](0000-template.md) | ADR Template | — | 2026-12-20 | `docs/adr/0000-template.md` |
| [0001](0001-gitops-flux-sops-age.md) | Declarative GitOps with Flux CD and SOPS/Age Secrets | `Accepted` | 2026-12-20 | `clusters/my-homelab/`, `apps/base/kustomization.yaml`, `.sops.yaml` |
| [0002](0002-hybrid-topology-wireguard-calico.md) | Cluster Topology & Networking: Calico VXLAN on Local Bare Metal (Retiring Oracle Cloud / WireGuard) | `Accepted` | 2026-12-20 | `docs/NETWORK.md`, `AGENT_CONTEXT.md`, `docs/NETWORK_TROUBLESHOOTING.md` |
| [0003](0003-centralized-identity-authentik.md) | Centralized Identity & SSO with Authentik | `Accepted` | 2026-12-20 | `apps/base/authentik/`, `apps/base/kustomization.yaml` |
| [0004](0004-dedicated-ai-gateway.md) | Dedicated AI Gateway for Local & External LLM Routing (Bifrost OSS + IBM ContextForge Split) | `Accepted` | 2026-12-20 | `apps/base/bifrost/`, `apps/base/openwebui/`, `apps/base/paperclip/`, `apps/base/n8n/` |
| [0005](0005-zero-trust-calico-default-deny.md) | Zero-Trust Calico Default-Deny NetworkPolicies & Egress Confinement | `Proposed` | 2026-12-20 | `apps/base/mcp-servers/contextforge/groupme-netpol.yaml`, `apps/base/prometheus/calico-metrics-policy.yaml` |
| [0006](0006-mcp-governance-and-identity-propagation.md) | MCP Governance, Identity Propagation & Confused Deputy Mitigation | `Proposed` | 2026-12-20 | `apps/base/mcp-servers/contextforge/` |
| [0007](0007-deterministic-vs-agentic-orchestration.md) | Deterministic vs. Agentic Orchestration Boundary (n8n vs. Paperclip) | `Proposed` | 2026-12-20 | `apps/base/n8n/`, `apps/base/paperclip/`, `docs/GROWTH_OS_INFRASTRUCTURE.md` |
| [0008](0008-agent-observability-and-audit-trails.md) | Agent Observability, OpenTelemetry Pipelines & Immutable Audit Trails | `Proposed` | 2026-12-20 | `apps/base/phoenix/`, `apps/base/alloy/`, `apps/base/loki/` |
| [0009](0009-bare-metal-ingress-metallb-traefik.md) | Bare-Metal Ingress with Wired-Pinned MetalLB L2 and Traefik (NGINX Compat) | `Accepted` | 2026-12-20 | `apps/base/metallb-system/`, `apps/base/ingress-nginx/` |
| [0010](0010-node-pinned-local-storage.md) | Node-Pinned Local PersistentVolumes & Flux Prune-Safe Pausing | `Accepted` | 2026-12-20 | `apps/base/local-storage/`, `apps/base/kustomization.yaml`, `apps/base/backups/` |

---

## Quick-Start Checklist: Adding a New ADR

1. **Copy the template**: Copy [`0000-template.md`](0000-template.md) to `docs/adr/NNNN-short-kebab-title.md` using the next sequential 4-digit ID (never reuse or renumber existing IDs).
2. **Set the initial status**: Use one of the four lifecycle statuses:
   - `Proposed` — Architecture under review before manifests are written or merged.
   - `Accepted` — Approved and enforced in the cluster (or active policy baseline).
   - `Superseded` — Replaced by a newer ADR (link `Superseded by ADR-NNNN` in metadata).
   - `Deprecated` — No longer applicable (e.g., component decommissioned).
3. **Ground it in real constraints**: Cite real manifest paths, RAM/CPU ceilings, and concrete failure modes—avoid generic vendor marketing pros/cons.
4. **Define a verification test**: Every ADR must include a cluster-runnable check or failure test proving the decision holds.
5. **Update this index**: Add the new row to the ADR Index table above in the same commit/PR.
6. **Check for conflicts**: If a change contradicts an `Accepted` ADR, do not silently work around it—either supersede the old ADR or open a new `Proposed` ADR explaining the reversal.
