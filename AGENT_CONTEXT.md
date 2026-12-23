# K8S Homelab - AI Agent Context

This document provides context for AI agents working in this repository.

## Repository Purpose

GitOps-managed Kubernetes homelab running on local bare-metal infrastructure (`orangepi6plus` control plane + `quinn-hpprobook430g6` worker). **Oracle Cloud VMs (`oracle-wireguard`, `oracle-groupmebot`) are retired and no longer in use in the cluster.**

## Architecture Overview

```
NODES (local LAN only — Oracle Cloud VMs retired):
├── orangepi6plus (Control Plane, ARM64) - 192.168.8.236
└── quinn-hpprobook430g6 (Worker, x86_64) - 192.168.8.162

NETWORKING:
├── CNI: Calico (VXLAN mode)
├── Pod CIDR: 10.244.0.0/16
└── Service CIDR: 10.96.0.0/12
```

## Key File Locations

| Path | Purpose |
|------|---------|
| `apps/base/` | Kubernetes manifests for all applications |
| `apps/base/kustomization.yaml` | Main app resource list |
| `apps/base/local-storage/storage.yaml` | PersistentVolume definitions |
| `clusters/my-homelab/` | Flux kustomization definitions |
| `docs/adr/` | Architecture Decision Records (`Accepted` baselines & `Proposed` designs) |
| `docs/` | Documentation |

## Architecture Decision Records (ADRs) — Agent Rules

All AI coding agents modifying or proposing changes to this repository MUST follow these rules:

1. **Read relevant ADRs first:** Check `docs/adr/README.md` and read any relevant ADRs in `docs/adr/` before proposing architectural changes, new workloads, or manifest modifications.
2. **Flag conflicts explicitly:** If a requested change conflicts with an `Accepted` ADR, call out the conflict and trade-offs explicitly to the user rather than silently working around the decision. Do not supersede or bypass an `Accepted` ADR without explicit approval.
3. **Draft a `Proposed` ADR for new boundaries:** Whenever introducing a new platform component, ingress/egress path, identity flow, storage pattern, or security boundary, draft a new `Proposed` ADR using `docs/adr/0000-template.md` and register it in `docs/adr/README.md` before or alongside implementing manifests.

## GitOps Workflow

1. Manifests in `apps/base/<app>/` define Kubernetes resources
2. Flux monitors GitHub repo and applies changes automatically
3. HelmReleases use Flux HelmRepository sources
4. Secrets managed via SOPS encryption

## Common Tasks

### Adding a New Application
1. Create `apps/base/<app>/` directory
2. Add manifests (deployment, service, ingress, pvc)
3. Create `kustomization.yaml` listing resources
4. Add to `apps/base/kustomization.yaml`
5. If using local storage, add PV to `apps/base/local-storage/storage.yaml`
6. Commit and push - Flux will apply

### Deploying Changes
```bash
git add -A && git commit -m "message" && git push
flux reconcile kustomization apps --with-source
```

## Known Issues & Fixes

### DNS Fails Cluster-Wide
**Cause**: CoreDNS pods unhealthy or cross-node Calico VXLAN broken
**Fix**: See `docs/NETWORK_TROUBLESHOOTING.md`

### Calico Pods Stuck 0/1
**Cause**: VXLAN MTU error from wrong interface detection
**Fix**: Delete vxlan.calico device, restart Calico pod

### Ingress VIP Unreachable From LAN Despite Ready Pods (2026-10-13)
**Observed**: MetalLB elected the HP worker on Wi-Fi (`wlp2s0`). The Mac could not resolve ARP for `192.168.8.40`, while HTTPS through the Pi's NodePort worked. A node-local request to a LoadBalancer IP alone does not verify external advertisement.
**Fix**: `L2Advertisement` pins `first-pool` to `orangepi6plus` / wired `enp97s0`; speaker `--ignore-exclude-lb` permits the control-plane node despite kubeadm's default exclusion label. Keep the existing ingress traffic policy (legacy Oracle hostname exclusions remain in manifests as harmless no-ops). Verify the normal VIP from an external LAN client after changes.

### Batched Image Upgrades Stall (2026-10-05)
**Cause**: Shared slow uplink + kubelet serialized pulls. Bumping many images at once (incl. the ~1.7 GB Paperclip image) left every new pull on a node hung for 25+ min; `Recreate` Deployments (Paperclip, Prometheus, qdrant) and the Alloy DaemonSet were down meanwhile, and pods stuck pulling would not finish `Terminating`.
**Fix**: Roll back to the cached tag; force-delete pods stuck `Terminating` that never started; delete a never-Ready StatefulSet pod (e.g. `prometheus-alertmanager-0`) so it takes the restored revision.
**Prevention**: Bump one or two images per push; pre-pull large images on the target node first. Do not change images in existing Jobs (`n8n-import-*`): Job templates are immutable and the failed dry-run blocks the whole `apps` Kustomization — rename the Job instead.

## Node Scheduling Constraints

| Workload | Node | Reason |
|----------|------|--------|
| Prometheus | quinn-hpprobook430g6 | Needs local storage |
| Grafana | quinn-hpprobook430g6 | Needs local storage |
| Loki | quinn-hpprobook430g6 | Needs local storage |
| n8n | quinn-hpprobook430g6 | Needs local storage |
| changedetection | quinn-hpprobook430g6 | Needs local storage |
| Paperclip | orangepi6plus | Needs local storage on the Pi |

> **Retired Oracle Cloud VMs**: `oracle-wireguard` and `oracle-groupmebot` are **no longer part of the cluster** — all active nodes are local (`orangepi6plus` and `quinn-hpprobook430g6`). Legacy `NotIn` hostname affinities for those retired nodes still exist in a few manifests (e.g., `metrics-server`, `metallb-system`, `changedetection`) as harmless leftovers.

## LLM Inference Plane (Bifrost OSS)

All API-key LLM inference is routed through **Bifrost OSS** (`apps/base/bifrost/`, `ADR-0004`), strictly separated from IBM Context Forge (Bifrost MCP gateway stays off):
- Internal OpenAI-compatible URL: `http://bifrost.apps.svc.cluster.local:8080/v1` (mandatory Virtual Keys enforced on all inference requests)
- Admin UI: `https://bifrost.k8s.local` (Authentik ForwardAuth + SOPS-encrypted `bifrost-admin-credentials` bootstrap)
- Shared PostgreSQL database: `bifrost` on `postgres-service:5432`
- Consumer Virtual Keys (`bifrost-consumer-keys`): `VK_OPENWEBUI` (\$20/mo, Free→Paid Gemini failover), `VK_N8N` (\$10/mo, Gemini Free-tier only + n8n `openAiApi` credential `Bifrost AI Gateway (vk-n8n)`), `VK_PAPERCLIP` (\$25/mo, Free→Paid Gemini failover + declarative `paperclip-opencode-config` ConfigMap; global `OPENAI_*` stays unset so `codex_local`/`claude_local` OAuth agents remain untouched)
- Gemini Failover: `Free tier` (`weight: 1`) → `Paid Tier` (`weight: 0`, `ref: env.GEMINI_API_KEY`) with `network_config.max_retries: 2`

## MCP Integration

All MCP tools are routed exclusively through **IBM Context Forge** (`v1.1.4`, `ADR-0006`):
- Cluster URL: `http://context-forge.apps.svc.cluster.local:4444` (`AUTH_REQUIRED=true`, `MCP_REQUIRE_AUTH=true`)
- Admin UI: `http://mcp.k8s.local` (Authentik 2026.11.1 OIDC SSO via `/auth/sso`, SOPS-encrypted `context-forge-oidc`, `SSO_API_TOKEN_AUTH_ENABLED=true` with `api_audience=context-forge`, group-to-team RBAC mapping for `homelab-admins` / `mcp-operators` / `mcp-readonly`, per-user OAuth DB token storage + RFC 8693 `actor_token` delegation via `context-forge-gateway` Actor)
- Backends (native Streamable HTTP): Azure, ClickUp (`mcp-operators` team), GroupMe (`public` with `X-Upstream-Authorization` passthrough), Kubernetes (`v0.2.0` read-only, `homelab-admins` team), Postgres (`bytebase/dbhub:2.4.0` read-only multi-DB, `homelab-admins` team), and n8n (native `/mcp-server/http`, `homelab-admins` team)
- OpenWebUI connects exclusively to Context Forge Virtual Servers (`/servers/<id>/mcp`)

## Important Configuration Details

### Calico IP Autodetection
Set to `interface=eth0,en.*,ens.*` so Calico binds to physical LAN interfaces rather than virtual/tunnel interfaces.

### HelmRelease API Version
All HelmReleases use `helm.toolkit.fluxcd.io/v2` (not v2beta1).

## Debugging Commands

```bash
# Check node status
kubectl get nodes -o wide

# Check Flux status
flux get all -A

# Check DNS
kubectl run -it --rm dns-test --image=busybox --restart=Never -- nslookup kubernetes.default.svc.cluster.local

# Check Calico
kubectl get pods -n kube-system -l k8s-app=calico-node -o wide
kubectl logs -n kube-system -l k8s-app=calico-node --tail=20
```

## Contact

Repository owner: Quinn Favo
