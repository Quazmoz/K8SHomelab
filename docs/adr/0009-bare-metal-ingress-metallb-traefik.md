# ADR-0009: Bare-Metal Ingress with Wired-Pinned MetalLB L2 and Traefik (NGINX Compat)

- **Status:** `Accepted`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/metallb-system/config.yaml`, `apps/base/metallb-system/kustomization.yaml`, `apps/base/metallb-system/metallb-native.yaml`, `apps/base/ingress-nginx/traefik.yaml`, `apps/base/ingress-nginx/service.yaml`

---

## Context & Problem Statement

Bare-metal Kubernetes clusters have no cloud LoadBalancer controller to allocate LAN VIPs for `type: LoadBalancer` Services. Two real incidents shaped our current ingress stack:
1. **Wi-Fi ARP blackhole (2026-10-13):** MetalLB L2 elected `quinn-hpprobook430g6` over Wi-Fi (`wlp2s0`) to announce the ingress VIP `192.168.8.40`. LAN clients (Mac) could not resolve ARP for `192.168.8.40` even though all pods and node-local curls were healthy.
2. **Upstream Ingress-NGINX maintenance & GitHub raw outages:** Migrating away from legacy `ingress-nginx` controller pods risked rewriting 15+ application `Ingress` manifests (and their `nginx.ingress.kubernetes.io/*` annotations), while fetching MetalLB's upstream manifest over raw GitHub URLs broke Flux reconciliation during GitHub raw outages (2026-12-02).

## Decision Drivers

- **Security:** Run the ingress controller non-root (`UID 65532`), read-only root filesystem, `drop: [ALL]` capabilities, and namespace-scoped RBAC (`apps` only, plus cluster `IngressClass` read).
- **Blast Radius:** Keep LAN VIP advertisement deterministic on wired Ethernet (`enp97s0`) and preserve all existing `IngressClass: nginx` manifests during controller migration.
- **GitOps Compatibility:** Vendor the versioned MetalLB manifest in Git so Flux reconciles offline from external raw-URL blips.
- **Homelab RAM/CPU Limits:** Single lightweight ingress pod (`20m` CPU / `64Mi` RAM request; `512Mi` limit) supporting 3600s streaming timeouts for OpenWebUI/MCP/SSE.
- **Cost:** Zero hardware LB or cloud load-balancer cost.

## Considered Options

- **Option 1: MetalLB L2 (Pinned to Wired `orangepi6plus` `enp97s0`) + Traefik v3.8.3 with NGINX Compatibility Provider (Chosen)**
  - *Pros:* Deterministic ARP resolution on wired LAN (`192.168.8.40-192.168.8.99`); `--providers.kubernetesingressnginx=true` keeps every existing `ingressClassName: nginx` and `nginx.ingress.kubernetes.io/*` annotation working unmodified; hardened single-binary Go pod (`traefik:v3.8.3`, 64Mi request); vendored `metallb-native.yaml` eliminates remote fetch failures.
  - *Cons:* Single-node L2 announcer (`orangepi6plus`)—if the Pi goes down, VIP `192.168.8.40` does not fail over to the Wi-Fi worker (acceptable because the Pi is also the sole control plane); `allowsnippetannotations=true` widens ingress config surface if untrusted users could edit `Ingress` objects.
- **Option 2: Keep Upstream `ingress-nginx` + Unconstrained MetalLB L2**
  - *Pros:* Native NGINX annotation support.
  - *Cons:* Reintroduces the Wi-Fi ARP blackhole whenever MetalLB elects `quinn-hpprobook430g6`; higher memory/CVE churn on legacy `ingress-nginx`.
- **Option 3: NodePort + External Reverse Proxy / Cloudflare Tunnel**
  - *Pros:* No MetalLB needed.
  - *Cons:* Breaks clean LAN `*.k8s.local` port 80/443 routing, adds external tunnel dependency for internal-only services, or introduces an unmanaged host proxy outside Flux.

## Decision Outcome

**Chosen option:** **Wired-Pinned MetalLB L2 + Traefik v3.8.3 (`kubernetesingressnginx` provider)**

- `apps/base/metallb-system/config.yaml` defines `IPAddressPool/first-pool` (`192.168.8.40-192.168.8.99`) and pins `L2Advertisement` exclusively to `kubernetes.io/hostname: orangepi6plus` on wired interface `enp97s0`. `apps/base/metallb-system/kustomization.yaml` patches the speaker DaemonSet with `--ignore-exclude-lb` so kubeadm's control-plane exclusion label does not block VIP announcement, disables plain-HTTP pod scrape annotations on MetalLB v0.16+ HTTPS metrics, and loads the vendored `./metallb-native.yaml`.
- `apps/base/ingress-nginx/traefik.yaml` deploys `traefik:v3.8.3` on `quinn-hpprobook430g6` watching `apps` for `IngressClass: nginx` (`k8s.io/ingress-nginx`) with 3600s read timeouts for LLM streaming, fronted by `Service/ingress-nginx-controller` (`metallb.io/loadBalancerIPs: 192.168.8.40`, `externalTrafficPolicy: Cluster`).

## Security & Operational Consequences

- **Positive:** Reliable LAN VIP resolution from external clients; zero-rewrite migration off legacy `ingress-nginx`; hardened non-root Traefik container with minimal `apps`-only RBAC; Flux builds survive GitHub raw outages.
- **Negative:** `externalTrafficPolicy: Cluster` adds one LAN hop from `orangepi6plus` (ARP owner) to `quinn-hpprobook430g6` (Traefik pod) and SNATs client source IPs. Keeping `allowsnippetannotations=true` requires that only trusted GitOps maintainers can author `Ingress` resources.
- **Blast-Radius Impact:** All `*.k8s.local` HTTP/HTTPS UIs depend on this single MetalLB VIP + Traefik pod. Cluster-internal Service-to-Service traffic (ClusterIP) remains unaffected if Traefik restarts.

## Verification / Failure Test

1. **External LAN VIP check (do NOT rely on node-local curl alone):**
   ```bash
   # From a separate LAN machine (e.g., Mac):
   arp -a | grep 192.168.8.40
   curl -I http://homepage.k8s.local
   curl -kI https://paperclip.k8s.local/api/health
   ```
2. **MetalLB L2 election & Traefik readiness check:**
   ```bash
   kubectl -n metallb-system get servicel2statuses
   kubectl -n ingress-nginx get deploy,svc,pods -o wide
   ```
3. **Failure test:** Delete the `traefik` pod and verify it returns `1/1 Ready` and resumes serving `192.168.8.40` within 15 seconds while `orangepi6plus` retains the VIP lease.
