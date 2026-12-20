# ADR-0002: Cluster Topology & Networking — Calico VXLAN on Local Bare Metal (Retiring Oracle Cloud / WireGuard)

- **Status:** `Accepted`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `docs/NETWORK.md`, `docs/NETWORK_TROUBLESHOOTING.md`, `AGENT_CONTEXT.md`, `apps/base/metallb-system/kustomization.yaml`, `apps/base/prometheus/calico-metrics-policy.yaml`

---

## Context & Problem Statement

This cluster originally spanned heterogeneous local bare-metal hardware and two Oracle Cloud free-tier VMs (`oracle-wireguard`, `oracle-groupmebot`) bridged over a cross-cloud WireGuard mesh (`10.49.104.0/24`). That hybrid WAN topology introduced recurring failure modes documented in `AGENT_CONTEXT.md` and `docs/NETWORK_TROUBLESHOOTING.md`:

- **Calico interface & MTU failures:** When Calico autodetected a tunnel/virtual interface instead of a physical NIC, `vxlan.calico` failed with `invalid argument` MTU errors, leaving `calico-node` stuck `0/1` and breaking cross-node CoreDNS resolution.
- **L2 / UDP gossip incompatibility:** MetalLB memberlist gossip failed across WireGuard, requiring explicit `NotIn` hostname exclusions for the Oracle nodes.
- **WAN latency & availability drag:** Cross-WAN pod traffic and stale `NotReady` cloud nodes degraded cluster stability and monitoring signal without providing value once workloads consolidated locally.
- **Tailscale fwmark collision (2026-12-20):** Adding host-level `tailscaled` on the local nodes for pod egress to a remote inference peer (`aibox` on `100.115.227.16`) collided with Calico's default `iptablesMarkMask` (`0xffff0000`), silently blackholing pod packets to `100.64.0.0/10`.

## Decision Drivers

- **Security:** Keep the Kubernetes control plane and east-west pod network off the public Internet; require a CNI that enforces Kubernetes `NetworkPolicy` (prerequisite for ADR-0005).
- **Blast Radius:** Isolate WAN/peer connectivity from cluster control-plane and CNI stability; eliminate cross-cloud single points of failure.
- **GitOps Compatibility:** Keep CNI and node-affinity conventions predictable across heterogeneous ARM64 + x86_64 hardware.
- **Homelab RAM/CPU Limits:** Two local bare-metal nodes only (`orangepi6plus` ARM64 control plane at `192.168.8.236` + `quinn-hpprobook430g6` x86_64 worker at `192.168.8.162`); avoid running extra CNI/mesh operators when host-level networking suffices.
- **Cost:** Zero cloud VM or managed networking spend.

## Considered Options

- **Option 1: Local Bare-Metal ARM64 + x86_64 with Calico VXLAN + Host-Level Tailscale Egress (Chosen)**
  - *Pros:* Eliminates WAN jitter and cloud VM maintenance; Calico VXLAN works identically across mixed ARM64/x86_64 LAN NICs (`Pod CIDR 10.244.0.0/16`, `Service CIDR 10.96.0.0/12`) and natively enforces `NetworkPolicy`; host-level `tailscaled` provides peer egress (`aibox`) with near-zero RAM overhead once Calico's `iptablesMarkMask` is scoped to `0xff000000`.
  - *Cons:* Only two failure domains (single control plane on `orangepi6plus`, single x86_64 worker on `quinn-hpprobook430g6`); mixed-arch scheduling requires explicit `nodeSelector`/`nodeAffinity` on x86-only images (e.g., OpenWebUI, Phoenix); host-level `FelixConfiguration` and `tailscaled` live outside Flux GitOps.
- **Option 2: Retain Hybrid Bare-Metal + Oracle Cloud over WireGuard (`10.49.104.0/24`)**
  - *Pros:* Free public egress IP and off-site worker capacity on Oracle Always Free VMs.
  - *Cons:* Fragile cross-WAN VXLAN MTU and DNS timeouts; requires MetalLB/workload exclusions on every cluster-wide DaemonSet; Oracle free-tier reclamation risk. Retired as of `2026-12-20`.
- **Option 3: Flannel CNI or Tailscale Kubernetes Operator**
  - *Pros:* Flannel is simpler to bootstrap; Tailscale Operator manages peer routes declaratively via K8s CRDs.
  - *Cons:* Flannel does **not** enforce Kubernetes `NetworkPolicy` (blocking zero-trust ADR-0005); Tailscale K8s Operator adds unnecessary pod/RAM/OAuth overhead when only outbound pod egress to a peer tailnet IP is needed.

## Decision Outcome

**Chosen option:** **Local Bare-Metal Heterogeneous Cluster on Calico VXLAN (Oracle Cloud / WireGuard Retired)**

1. **Cluster membership:** Retire `oracle-wireguard` and `oracle-groupmebot` (and the `10.49.104.0/24` cluster WireGuard mesh). All active cluster nodes reside on the home LAN (`192.168.8.0/24`): `orangepi6plus` (ARM64 control plane, `192.168.8.236`) and `quinn-hpprobook430g6` (x86_64 worker, `192.168.8.162`). Existing `NotIn: [oracle-wireguard, oracle-groupmebot]` affinities in `metallb-system`, `metrics-server`, and `changedetection` remain as harmless no-ops rather than churning stable manifests.
2. **Calico VXLAN configuration:** Pin Calico IP autodetection strictly to physical LAN interfaces (`interface=eth0,en.*,ens.*`) so tunnel interfaces (`tailscale0`, legacy `wg0`) are never selected for VXLAN encapsulation.
3. **Tailscale coexistence:** Keep `FelixConfiguration/default` `spec.iptablesMarkMask: 4278190080` (`0xff000000`) so Calico marks stay in `0x01000000`–`0xff000000`, leaving `0x00ff0000` (`0x40000`/`0x80000`) exclusively to host `tailscaled` and `0x00004000` to `kube-proxy`. Never pass `--accept-routes=true` to `tailscale up` without verifying peer routes do not overlap `192.168.8.0/24`, `10.244.0.0/16`, or `10.96.0.0/12`.

## Security & Operational Consequences

- **Positive:** Stable sub-millisecond LAN pod networking; full `NetworkPolicy` enforcement readiness; reduced attack surface with zero cloud-hosted cluster nodes; clean pod egress to Tailscale inference peers without operator bloat.
- **Negative:** No HA control plane—rebooting `orangepi6plus` pauses Kubernetes API operations (and `orangepi6plus` lacks an RTC battery, so pre-NTP reboots can leave stale `Exited` static control-plane containers requiring `crictl` cleanup). CoreDNS reads `/run/systemd/resolve/resolv.conf` (`192.168.8.1`), so pods reach Tailscale peers by IP (`100.115.227.16`) unless a CoreDNS forward block or static `Service`/`Endpoints` is added.
- **Blast-Radius Impact:** Misconfiguring Calico's `IP_AUTODETECTION_METHOD` or resetting `iptablesMarkMask` breaks either cluster-wide cross-node DNS or all pod-to-Tailscale egress.

## Verification / Failure Test

1. **Cross-node Calico & DNS check:**
   ```bash
   kubectl get nodes -o wide
   kubectl get pods -n calico-system -l k8s-app=calico-node -o wide
   kubectl run -it --rm dns-test --image=busybox --restart=Never -- nslookup kubernetes.default.svc.cluster.local
   ```
2. **Calico/Tailscale fwmark isolation audit:**
   ```bash
   kubectl get felixconfiguration default -o jsonpath='{.spec.iptablesMarkMask}{"\n"}'
   # Expected: 4278190080 (0xff000000)
   ```
3. **Failure test (cross-node reachability):** Schedule a pod on `orangepi6plus` and curl a ClusterIP service backed by a pod on `quinn-hpprobook430g6` (and vice versa) to confirm bidirectional VXLAN health.
