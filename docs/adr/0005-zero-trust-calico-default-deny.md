# ADR-0005: Zero-Trust Calico Default-Deny NetworkPolicies & Egress Confinement

- **Status:** `Proposed`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/mcp-servers/contextforge/groupme-netpol.yaml`, `apps/base/prometheus/calico-metrics-policy.yaml`, `apps/base/apply-os/apply-os.yaml`, `Planned: apps/base/network-policies/`

---

## Context & Problem Statement

The `apps` namespace is currently flat-trust by default. Aside from isolated ingress policies (`groupme-netpol.yaml`, `calico-metrics-policy.yaml`, `apply-os.yaml`), any pod in `apps` can:
1. **Pivot laterally across the cluster:** Reach `postgres-service:5432`, `redis:6379`, `kubernetes-mcp-server:8080`, `postgres-mcp:8000`, `n8n:5678`, or `paperclip:3100` directly—bypassing IBM Context Forge and Traefik. Even `groupme-netpol.yaml` currently permits direct ingress from `openwebui` and `n8n` instead of locking exclusively to `context-forge`.
2. **Bypass the AI Gateway and exfiltrate data:** Make unrestricted outbound TCP/UDP connections to `0.0.0.0/0` (public LLM APIs, arbitrary webhooks, attacker C2) and to LAN/Tailscale hosts (`192.168.8.0/24`, `100.64.0.0/10`).

Perimeter trust (home LAN isolation, and previously the retired WireGuard mesh) provides zero defense once an AI agent executes a prompt-injected tool call, an `n8n` workflow fetches an untrusted URL, or a container image carries a compromised dependency. Because Calico VXLAN is already our CNI (ADR-0002), we already pay for a `NetworkPolicy`-capable data plane without using it.

## Decision Drivers

- **Security:** Enforce least-privilege L3/L4 east-west and north-south boundaries—specifically confining external LLM API egress to `ai-gateway` (ADR-0004).
- **Blast Radius:** Prevent a compromised chat UI, workflow runner, or MCP backend from reaching databases, bypassing Context Forge, or exfiltrating secrets to the Internet.
- **GitOps Compatibility:** Standard Kubernetes `networking.k8s.io/v1` `NetworkPolicy` manifests managed by Flux in `apps/base/` (no proprietary CNI lock-in unless L7/FQDN rules are explicitly needed).
- **Homelab RAM/CPU Limits:** Zero additional pods or RAM—enforced directly in kernel `iptables`/Calico Felix on existing nodes while preserving `iptablesMarkMask: 0xff000000` for Tailscale coexistence (ADR-0002).
- **Cost:** $0 (native Calico OSS).

## Considered Options

- **Option 1: Calico Default-Deny Ingress + Egress in `apps` with Label-Based Allowlists (Chosen)**
  - *Pros:* Zero extra RAM/CPU; declarative standard K8s `NetworkPolicy` YAML in Flux; cleanly confines external LLM API egress to `ai-gateway` and locks MCP backends strictly to `context-forge`; immediately closes lateral movement to `postgres-service` and `redis`.
  - *Cons:* Standard K8s `NetworkPolicy` operates at L3/L4 (CIDR/pod/namespace), not DNS FQDNs—so pods that require general public HTTPS (e.g., `ai-gateway`, `searxng`, `changedetection`) allow `0.0.0.0/0` minus private CIDRs on TCP 443 rather than FQDN-level allowlists (unless paired with an egress proxy). Risk of accidental self-lockout if DNS (`kube-system:53`) or Prometheus scrape rules are omitted.
- **Option 2: Service Mesh (Istio / Cilium L7 + FQDN Policies)**
  - *Pros:* Adds mTLS everywhere and DNS-aware FQDN egress policies.
  - *Cons:* Istio sidecars blow past our 2-node RAM ceiling; migrating CNI from Calico to Cilium is a high-risk bare-metal rebuild with no immediate need beyond what Calico + Envoy AI Gateway already solve.
- **Option 3: Perimeter Trust + Application-Level Auth Only (Status Quo)**
  - *Pros:* Zero policy maintenance.
  - *Cons:* One SSRF or prompt-injected shell/code execution inside `n8n`, `openwebui`, or an MCP pod can directly hit `postgres-service`, bypass `ai-gateway`, and exfiltrate secrets to any Internet IP.

## Decision Outcome

**Proposed option:** **Phased Calico Default-Deny Ingress & Egress (`networking.k8s.io/v1`) in `apps`**

Enforce explicit deny-by-default across `apps` in four safe rollout phases:
1. **Baseline guardrails (must land first):**
   - `default-deny-all` (`policyTypes: [Ingress, Egress]`, empty `podSelector: {}`) in `apps`.
   - `allow-dns-egress` permitting UDP/TCP `53` to `kube-system` (`k8s-app: kube-dns`) for all pods in `apps`.
   - `allow-monitoring-ingress` permitting `prometheus` scrapes and `traefik` (`namespace: ingress-nginx`) ingress to labeled web workloads.
2. **Tiered East-West Allowlists:**
   - **Data tier (`postgres-service:5432`, `redis:6379`):** Ingress allowed *only* from explicit DB/cache clients (`openwebui`, `context-forge`, `grafana`, `authentik`, `phoenix`, `postgres-mcp`, `backups`).
   - **MCP backends (`kubernetes-mcp-server`, `postgres-mcp`, `azure-mcp-go`, `clickup-mcp-server`, `groupme-backend`):** Ingress allowed **exclusively** from `app: context-forge` (tightening `groupme-netpol.yaml` to remove direct `openwebui`/`n8n` bypasses).
   - **Observability (`alloy:4317/4318`, `phoenix:4317`, `loki:3100`):** Ingress allowed only from instrumented workloads and Alloy.
3. **LLM Egress Confinement (Core Zero-Trust Rule):**
   - **AI workloads (`openwebui`, `openclaw`, `hermes-agent`, `postgres-mcp`, `kubernetes-mcp-server`):** Egress to public Internet (`0.0.0.0/0` outside `10.244.0.0/16` and `10.96.0.0/12`) is **DENIED**. LLM calls must traverse `ai-gateway` (ADR-0004).
   - **`ai-gateway` only:** Permitted egress to public HTTPS (`443`) for upstream LLM providers and to Tailscale inference peer `100.115.227.16/32` (`aibox`), while denying `192.168.8.0/24` LAN scanning and link-local `169.254.0.0/16`.
   - **Explicitly scoped egress exceptions:** Documented per-workload policies for `searxng` / `changedetection` (public HTTP/HTTPS fetchers only, RFC1918/pod/service CIDRs blocked), `n8n` (external SaaS webhooks/APIs as required, never direct LLM endpoints once migrated), and `paperclip` (GitHub/connector HTTPS + subscription CLIs until proxied).
4. **Control-plane protection:** Keep `flux-system` and `kube-system` isolated; only `kubernetes-mcp-server` (read-only) and infrastructure controllers hold egress to the Kubernetes API endpoint (`192.168.8.236:6443` / `10.96.0.1:443`).

## Security & Operational Consequences

- **Positive:** Turns "route through the AI Gateway and Context Forge" from a convention into a kernel-enforced invariant; contains blast radius of SSRF, prompt injection, and compromised containers; adds zero RAM overhead.
- **Negative:** Every new workload added to `apps/base/` must ship an explicit `NetworkPolicy` or it will silently fail connectivity on boot; troubleshooting requires checking Calico Felix drops alongside app logs.
- **Blast-Radius Impact:** A malformed `default-deny-all` without `allow-dns-egress` will immediately break every app in `apps` (though `flux-system` in its own namespace stays healthy so GitOps rollback always works).

## Verification / Failure Test

Run negative tests from ephemeral pods wearing real workload labels to prove blocks are enforced at the kernel level:

```bash
# 1. Prove an AI workload CANNOT bypass ai-gateway to reach public LLM APIs (must timeout/fail):
kubectl -n apps run netpol-egress-test --rm -it --restart=Never \
  --labels="app=openwebui" --image=curlimages/curl -- \
  curl -sv --max-time 5 https://api.openai.com/v1/models

# 2. Prove OpenWebUI CANNOT bypass Context Forge to hit MCP backends directly (must fail):
kubectl -n apps run netpol-mcp-bypass --rm -it --restart=Never \
  --labels="app=openwebui" --image=busybox -- \
  nc -zv -w 3 kubernetes-mcp-server.apps.svc.cluster.local 8080

# 3. Prove an unauthorized pod CANNOT reach PostgreSQL (must fail):
kubectl -n apps run netpol-db-test --rm -it --restart=Never \
  --labels="app=searxng" --image=busybox -- \
  nc -zv -w 3 postgres-service.apps.svc.cluster.local 5432

# 4. Positive test: CoreDNS + Context Forge -> kubernetes-mcp-server + ai-gateway -> upstream all succeed.
```
