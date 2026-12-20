# Network Troubleshooting Guide

Common networking issues in this homelab and how to resolve them.

> **Note (Oracle Cloud VMs Retired):** Oracle Cloud VMs (`oracle-wireguard`, `oracle-groupmebot`) and the WireGuard hybrid cluster mesh (`10.49.104.0/24`) are **no longer in use in the cluster**. All cluster traffic runs between the two local nodes (`orangepi6plus` and `quinn-hpprobook430g6`).

## Quick Reference

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| DNS timeouts in cluster | CoreDNS pods unhealthy or Calico VXLAN broken | Restart CoreDNS; verify Calico first |
| Flux reconcile fails | DNS can't resolve github.com | Fix CoreDNS first |
| Cross-node pods can't communicate | Calico VXLAN broken | Restart Calico, delete `vxlan.calico` device |
| Ingress VIP `192.168.8.40` unreachable on LAN | MetalLB speaker not advertising on wired `enp97s0` | Verify `L2Advertisement` pins `orangepi6plus` / `enp97s0` |
| `kubectl top nodes` shows `<unknown>` | metrics-server pod unhealthy | Restart `metrics-server` in `kube-system` |

---

## Issue 1: CoreDNS Unhealthy / DNS Timeouts

### Symptoms
- `nslookup kubernetes.default.svc.cluster.local` times out
- Flux reconcile fails with DNS errors
- CoreDNS logs show "Failed to watch" errors

### Fix
```bash
kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide
kubectl -n kube-system rollout restart deployment coredns
kubectl run -it --rm dns-test --image=busybox --restart=Never -- nslookup kubernetes.default.svc.cluster.local
```

---

## Issue 2: Calico VXLAN MTU Error

### Symptoms
- Calico pods stuck at 0/1 Ready
- Logs show: `Failed to set vxlan tunnel device MTU error=invalid argument`
- Calico autodetects a tunnel/virtual interface instead of the LAN NIC

### Cause
Calico tries to create a VXLAN tunnel on a non-LAN interface with a reduced MTU.

### Fix
```bash
# Delete bad VXLAN device on affected node
ssh <node> "sudo ip link delete vxlan.calico"

# Delete stuck Calico pod
kubectl delete pod -n calico-system <calico-node-xxx>
```

### Prevention
Keep Calico IP autodetection constrained to physical LAN interfaces (`interface=eth0,en.*,ens.*`).

---

## Issue 3: Cross-Node Pod Communication Broken

### Symptoms
- Pods can communicate on same node but not across nodes
- DNS works only when test pod lands on same node as CoreDNS

### Fix
```bash
# Restart Calico on all nodes
kubectl rollout restart daemonset calico-node -n calico-system

# Wait for all to become 1/1 Ready
kubectl get pods -n calico-system -l k8s-app=calico-node -w
```

---

## Issue 4: Metrics Unavailable (`kubectl top` / Grafana)

### Symptoms
- `kubectl top nodes` fails or returns `<unknown>`

### Fix
```bash
kubectl rollout restart deployment metrics-server -n kube-system
kubectl get pods -n kube-system -l k8s-app=metrics-server
```

---

## Recovery Sequence After Major Outage

Run these in order:

```bash
# 1. Verify both local nodes are Ready
kubectl get nodes -o wide

# 2. Restart Calico
kubectl rollout restart daemonset calico-node -n calico-system

# 3. Wait for Calico
sleep 30
kubectl get pods -n calico-system -l k8s-app=calico-node

# 4. Restart CoreDNS
kubectl rollout restart deployment coredns -n kube-system

# 5. Test DNS
kubectl run -it --rm dns-test --image=busybox --restart=Never -- nslookup kubernetes.default.svc.cluster.local

# 6. If DNS works, reconcile Flux
kubectl annotate kustomization apps reconcile.fluxcd.io/requestedAt="$(date +%s)" --overwrite -n flux-system
kubectl -n flux-system get kustomizations
```
