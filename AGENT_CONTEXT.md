# K8S Homelab - AI Agent Context

This document provides context for AI agents working in this repository.

## Repository Purpose

GitOps-managed Kubernetes homelab running on hybrid infrastructure (local nodes + Oracle Cloud VMs).

## Architecture Overview

```
NODES:
├── orangepi6plus (Control Plane) - 192.168.8.236 / wg: 10.49.104.3
├── quinn-hpprobook430g6 (Worker) - 192.168.8.162 / wg: 10.49.104.6
├── oracle-wireguard (Worker) - wg: 10.49.104.1 (Oracle Cloud)
└── oracle-groupmebot (Worker) - wg: 10.49.104.4 (Oracle Cloud)

NETWORKING:
├── CNI: Calico (VXLAN mode)
├── VPN: WireGuard mesh connecting all nodes
├── Pod CIDR: 10.244.0.0/16
└── Service CIDR: 10.96.0.10
```

## Key File Locations

| Path | Purpose |
|------|---------|
| `apps/base/` | Kubernetes manifests for all applications |
| `apps/base/kustomization.yaml` | Main app resource list |
| `apps/base/local-storage/storage.yaml` | PersistentVolume definitions |
| `clusters/my-homelab/` | Flux kustomization definitions |
| `docs/` | Documentation |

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

### Oracle VMs Go NotReady
**Cause**: WireGuard tunnel drops after network outage
**Fix**: `sudo systemctl restart wg-quick@wg0` on Pi

### DNS Fails Cluster-Wide
**Cause**: CoreDNS on Oracle VMs can't respond
**Fix**: See `docs/NETWORK_TROUBLESHOOTING.md`

### Calico Pods Stuck 0/1
**Cause**: VXLAN MTU error from wrong interface detection
**Fix**: Delete vxlan.calico device, restart Calico pod

### Ingress VIP Unreachable From LAN Despite Ready Pods (2026-10-13)
**Observed**: MetalLB elected the HP worker on Wi-Fi (`wlp2s0`). The Mac could not resolve ARP for `192.168.8.40`, while HTTPS through the Pi's NodePort worked. A node-local request to a LoadBalancer IP alone does not verify external advertisement.
**Fix**: `L2Advertisement` pins `first-pool` to `orangepi6plus` / wired `enp97s0`; speaker `--ignore-exclude-lb` permits the control-plane node despite kubeadm's default exclusion label. Keep Oracle exclusion and the existing ingress traffic policy. Verify the normal VIP from an external LAN client after changes.

### Batched Image Upgrades Stall (2026-10-05)
**Cause**: Shared slow uplink + kubelet serialized pulls. Bumping many images at once (incl. the ~1.7 GB Paperclip image) left every new pull on a node hung for 25+ min; `Recreate` Deployments (Paperclip, Prometheus, qdrant) and the Alloy DaemonSet were down meanwhile, and pods stuck pulling would not finish `Terminating`.
**Fix**: Roll back to the cached tag; force-delete pods stuck `Terminating` that never started; delete a never-Ready StatefulSet pod (e.g. `prometheus-alertmanager-0`) so it takes the restored revision.
**Prevention**: Bump one or two images per push; pre-pull large images on the target node first. Do not change images in existing Jobs (`n8n-import-*`): Job templates are immutable and the failed dry-run blocks the whole `apps` Kustomization — rename the Job instead.

## Node Scheduling Constraints

| Workload | Node | Reason |
|----------|------|--------|
| CoreDNS | Local nodes only | Oracle VMs have connectivity issues |
| Prometheus | quinn-hpprobook430g6 | Needs local storage |
| Grafana | quinn-hpprobook430g6 | Needs local storage |
| Loki | quinn-hpprobook430g6 | Needs local storage |
| n8n | quinn-hpprobook430g6 | Needs local storage |
| changedetection | quinn-hpprobook430g6 | Needs local storage; keep off Oracle |
| Paperclip | orangepi6plus | Needs local storage on the Pi |

| metrics-server | Non-Oracle nodes | API server connectivity |
| MetalLB speaker | Non-Oracle nodes | Network announcement |

> **Oracle Node Policy**: Oracle VMs (`oracle-wireguard`, `oracle-groupmebot`) are excluded from most workloads because WireGuard drops take them NotReady. Encoded as hostname `NotIn` affinity (metrics-server, MetalLB, changedetection) plus local-PV nodeAffinity. Do not schedule Growth OS acquisition onto Oracle.

## MCP Integration

All MCP tools are routed exclusively through **IBM Context Forge** (`v1.1.3`; MCPO retired 2026-12-18):
- Cluster URL: `http://context-forge.apps.svc.cluster.local:4444`
- Admin UI: `http://mcp.k8s.local`
- Backends (native Streamable HTTP): Azure, ClickUp, GroupMe (`X-Upstream-Authorization` passthrough), Kubernetes (`v0.2.0` read-only), Postgres (`bytebase/dbhub:2.3.0` read-only multi-DB), and n8n (native `/mcp-server/http`)
- OpenWebUI connects exclusively to Context Forge Virtual Servers (`/servers/<id>/mcp`)

## Important Configuration Details

### Calico IP Autodetection
Set to `interface=eth0,en.*,ens.*` to avoid detecting WireGuard interface.

### Prometheus Static Targets
Oracle VMs are scraped via static configs using WireGuard IPs since autodiscovery fails.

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

# Check WireGuard
sudo wg show
ping 10.49.104.1  # Oracle-wireguard
ping 10.49.104.4  # Oracle-groupmebot
```

## Contact

Repository owner: Quinn Favo
