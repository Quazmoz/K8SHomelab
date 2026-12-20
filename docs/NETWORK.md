# Homelab Network Architecture

## Overview

This homelab runs entirely on local bare-metal nodes on the home LAN (`192.168.8.0/24`).

> **Note (Oracle Cloud VMs Retired):** Oracle Cloud VMs (`oracle-wireguard`, `oracle-groupmebot`) and the cross-cloud WireGuard cluster mesh (`10.49.104.0/24`) are **no longer in use in the cluster**. All active Kubernetes nodes are local.

## Network Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                     HOME LAN (192.168.8.0/24)                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ┌───────────────────────────────┐                             │
│   │ orangepi6plus (Control Plane) │                             │
│   │ ARM64 · 192.168.8.236         │                             │
│   │ Wired: enp97s0 (MetalLB L2)   │                             │
│   └───────────────┬───────────────┘                             │
│                   │ Calico VXLAN (10.244.0.0/16)                │
│   ┌───────────────▼───────────────┐                             │
│   │ quinn-hpprobook430g6 (Worker) │                             │
│   │ x86_64 · 192.168.8.162        │                             │
│   │ Main stateful workloads       │                             │
│   └───────────────────────────────┘                             │
│                                                                 │
│   MetalLB L2 Pool: 192.168.8.40 - 192.168.8.99                  │
│   Ingress VIP:     192.168.8.40 (*.k8s.local)                   │
└─────────────────────────────────────────────────────────────────┘
```

## Active Node Configuration

| Node | Location | Role | Architecture | LAN IP | Notes |
|------|----------|------|--------------|--------|-------|
| `orangepi6plus` | Home LAN | Control Plane | ARM64 | `192.168.8.236` | API server, MetalLB L2 announcer (`enp97s0`), backups, Paperclip, lightweight MCP backends |
| `quinn-hpprobook430g6` | Home LAN | Worker | x86_64 | `192.168.8.162` | Primary workload node (databases, monitoring, OpenWebUI, n8n, Context Forge) |

*Retired:* `oracle-wireguard` (`10.49.104.1`) and `oracle-groupmebot` (`10.49.104.4`) were removed from the cluster and are no longer in use.

## Kubernetes Networking

| Component | Value |
|-----------|-------|
| Pod CIDR | `10.244.0.0/16` |
| Service CIDR | `10.96.0.0/12` |
| CNI | Calico (VXLAN mode) |
| LoadBalancer | MetalLB L2 (`192.168.8.40-192.168.8.99`, announced by `orangepi6plus` on `enp97s0`) |
| Ingress | Traefik (Kubernetes Ingress NGINX compatibility provider) at `192.168.8.40` |

## Adding a New Local Node

1. Provision containerd, kubelet, kubeadm, and kubectl matching the cluster Kubernetes version.
2. Join over the home LAN: `kubeadm join 192.168.8.236:6443 --token <token> --discovery-token-ca-cert-hash <hash>`.
3. Verify `calico-node` binds to the node's LAN interface and becomes `1/1 Ready`.

## Security Notes

> [!CAUTION]
> - Never commit private keys or join tokens to the repository
> - Rotate kubeadm tokens regularly
> - Keep Calico IP autodetection constrained to physical LAN interfaces (`interface=eth0,en.*,ens.*`) so tunnel interfaces are not selected

## Troubleshooting

```bash
# Check node status
kubectl get nodes -o wide

# Check Calico pods
kubectl get pods -n calico-system -l k8s-app=calico-node

# Check MetalLB speakers & VIP
kubectl get pods -n metallb-system
kubectl get servicel2statuses -n metallb-system
```

