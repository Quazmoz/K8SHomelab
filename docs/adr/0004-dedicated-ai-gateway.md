# ADR-0004: Dedicated AI Gateway for Local & External LLM Routing (Bifrost OSS + IBM ContextForge Split)

- **Status:** `Accepted`
- **Date:** 2026-12-21
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/bifrost/`, `apps/base/sources/helm-repositories.yaml`, `apps/base/postgres/postgres-init-scripts.yaml`, `apps/base/openwebui/openwebui-deployment.yaml`, `apps/base/n8n/`, `apps/base/paperclip/paperclip.yaml`, `apps/base/mcp-servers/contextforge/`

---

## Context & Problem Statement

LLM provider credentials and model routing are scattered across every AI workload in `apps`:
- `openwebui` (`apps/base/openwebui/openwebui-deployment.yaml`) carried a stale placeholder `OPENAI_API_BASE_URL` pointing at disabled `llama-cpp`, alongside UI-managed provider credentials in `openwebui_db`.
- `paperclip` (`apps/base/paperclip/paperclip.yaml`) injects `OLLAMA_API_KEY`, `CLOUDFLARE_API_KEY`, and `CLOUDFLARE_ACCOUNT_ID` directly via `paperclip-secrets`, alongside per-company CLI OAuth credentials on its PVC.
- `n8n` (`apps/base/n8n/`) stores LLM API keys inside its SQLite credential store.
- Paused autonomous agents (`openclaw`, `hermes-agent`) and local inference backends (such as `aibox` over Tailscale `100.115.227.16` or `orangepi-npu`) each require separate endpoint and secret wiring.

This creates four compounding failures:
1. **Credential blast radius:** Compromising or prompt-injecting any single app pod exposes raw external LLM API keys.
2. **No egress choke point:** Every AI workload requires direct outbound Internet access to external LLM APIs, blocking Calico egress confinement (ADR-0005).
3. **No unified token/dollar spend ceiling:** A runaway agent loop in n8n, Paperclip, or OpenClaw can burn provider quota invisibly across separate API keys.
4. **No declarative model failover:** Switching a workload from external cloud inference to local inference on `aibox` requires mutating per-app configs or UIs.

At the same time, **IBM ContextForge (`v1.1.3`)** already operates as our dedicated **MCP & Tool Governance Plane** (`apps/base/mcp-servers/contextforge/`, ADR-0006), enforcing SSRF allowlists, Virtual Server scoping, and per-user upstream header passthrough (`X-Upstream-Authorization`).

## Decision Drivers

- **Strict Plane Separation:** Keep the **LLM Inference Plane** (model routing, fallback, virtual keys, token/dollar budgets, inference telemetry) strictly decoupled from the **MCP & Tool Governance Plane** (IBM ContextForge, tool RBAC, SSRF isolation, Confused Deputy defense).
- **Zero Enterprise Paywall Lock-In:** Avoid gateways that gate essential security controls (OIDC/SSO, RBAC, audit logs, virtual-key governance) behind paid Enterprise licenses, and compensate cleanly for OSS dashboard auth gaps using existing cluster SSO (Authentik ForwardAuth, ADR-0003).
- **Security & Egress Isolation:** Hold upstream LLM API keys in **one** SOPS-encrypted gateway Secret (`bifrost-provider-keys`, encrypted at rest via `bifrost-encryption-key`) so workload pods only receive revocable, budgeted **Virtual Keys** and cannot reach public LLM endpoints directly.
- **Homelab RAM/CPU Limits:** Must run as a single lightweight pod on `quinn-hpprobook430g6` without adding CRD/operator sprawl or a dedicated database instance (reusing existing shared `postgres-service`).
- **Kubernetes & GitOps Fit:** Flux-managed HelmRelease with declarative plugin configuration (`telemetry`, `logging`, `governance`), explicit probes, graceful SSE drain, and Prometheus `/metrics` scraping.

## Considered Options

| Criterion | Bifrost OSS (Maxim AI) + IBM ContextForge | Envoy AI Gateway | LiteLLM Proxy OSS | Consolidate MCP into Bifrost / LiteLLM OSS |
|---|---|---|---|---|
| **RAM Footprint** | ~50–150 MiB Go binary (`128Mi` req / `512Mi` limit); reuses shared `postgres-service` | ~180–350 MiB total (Gateway API + Envoy Gateway controller + Envoy data plane) | ~350–700+ MiB Python/FastAPI steady state; spikes under concurrent streaming | Same as host gateway, but merges tool blast radius into inference plane |
| **OSS Licensing & Auth** | Apache-2.0 core with OSS virtual keys, budgets, telemetry, logging, and governance; **dashboard SSO secured via Authentik ForwardAuth** (compensating for OSS lacking native OIDC SSO) | CNCF Apache-2.0; native JWT/OIDC via `SecurityPolicy`, but higher CRD/operator overhead | MIT core, **Enterprise paywall** on OIDC/SSO admin auth, advanced RBAC, audit logs, and team governance | **Rejected:** Enterprise paywalls on OIDC SSO, RBAC, and audit logs in both Bifrost Enterprise and LiteLLM Enterprise; loses ContextForge's OSS MCP Virtual Servers & SSRF controls |
| **K8s / GitOps Fit** | Official Flux `HelmRelease` (`maximhq/bifrost`), zero CRD sprawl, clean `ClusterIP` + separate Authentik ForwardAuth Ingress | Native Gateway API CRDs (`AIGatewayRoute`, `AIServiceBackend`), but installs full Gateway API + Envoy operator lifecycle | Single Deployment + Postgres, but frequent upstream breaking changes | Collapses two independent failure domains into one upgrade/restart cycle |
| **Token/Dollar Budgets & Telemetry** | Native virtual keys (`x-bf-vk` / Bearer), per-key dollar & token budgets, cloud-to-local fallback, Prometheus `/metrics`, request header logging | Native `LLMRequestCost` + Redis limiter; no built-in dollar pricing catalog or UI | Mature spend tracking in Postgres, but heavier Python attack surface | No benefit to coupling MCP tool invocation to LLM token accounting |

- **Option 1: Bifrost OSS (LLM Inference Plane) + IBM ContextForge (MCP/Tool Governance Plane) (Chosen)**
  - *Pros:* Lowest RAM footprint (compiled Go binary, single replica on `quinn-hpprobook430g6`); reuses existing shared `postgres-service` (`bifrost` DB, automatically included in daily off-node backups per ADR-0010); OSS virtual keys, dollar/token budgets, multi-provider cloud-to-local fallback, logging, and Prometheus `/metrics` with zero CRD operator overhead; strict separation of duties preserves IBM ContextForge for MCP governance (ADR-0006).
  - *Cons:* Bifrost OSS does not include native OIDC SSO, RBAC, or enterprise audit logs for its web dashboard—mitigated by placing the Admin UI Ingress behind **Authentik ForwardAuth** (ADR-0003) and shipping structured logs/metrics to Loki/Prometheus (and Phoenix in Episode 3).
- **Option 2: Consolidate MCP into Bifrost OSS or LiteLLM OSS (Rejected)**
  - *Pros:* One fewer gateway service.
  - *Cons:* Violates plane separation and collides with Enterprise paywalls on OIDC SSO, RBAC, and audit logs in both Bifrost and LiteLLM. Replacing IBM ContextForge would forfeit its OSS MCP Virtual Server isolation, SSRF CIDR allowlists, and per-user `X-Upstream-Authorization` passthrough (ADR-0006), while turning an inference gateway restart or prompt-injection bug into full MCP tool exposure.
- **Option 3: Envoy AI Gateway (Deferred / Not Chosen for Episode 1)**
  - *Pros:* 100% CNCF Apache-2.0 with Kubernetes-native Gateway API CRDs.
  - *Cons:* Introduces Gateway API + Envoy Gateway control-plane pods and CRD upgrade burden on a constrained 2-node homelab, without Bifrost's built-in model pricing/dollar budgets and quick multi-provider failover UI.
- **Option 4: LiteLLM Proxy OSS (Rejected)**
  - *Pros:* Wide provider adapter matrix.
  - *Cons:* Enterprise paywall on OIDC/SSO, RBAC, and audit logs; heavy Python RAM footprint (350–700+ MiB) and higher CVE/breaking-change churn.

## Decision Outcome

**Chosen option:** **Bifrost OSS (`apps/base/bifrost/`) as the dedicated LLM Inference Plane, while explicitly preserving IBM ContextForge (`apps/base/mcp-servers/contextforge/`) as the separate MCP & Tool Governance Plane.**

Architecture contract:
1. **Strict Plane Separation:**
   - **Bifrost OSS** handles **LLM inference only**: multi-provider routing, cloud-to-local failover (`aibox` / cloud APIs), per-app Virtual Keys, token/dollar budgets, request logging, and Prometheus `/metrics`. `bifrost.mcp.enabled` is explicitly `false`.
   - **IBM ContextForge** remains the sole MCP & Tool Governance Plane (`http://context-forge.apps.svc.cluster.local:4444`, ADR-0006) and is untouched by Bifrost.
2. **Auth Split (Human UI vs. Machine Inference):**
   - **Human Admin UI (`https://bifrost.k8s.local`):** Exposed through Traefik (`ingressClassName: nginx`) protected by **Authentik ForwardAuth** (`nginx.ingress.kubernetes.io/auth-url` → `http://authentik.apps.svc.cluster.local:9000/outpost.goauthentik.io/auth/nginx`, with a dedicated unauthenticated `/outpost.goauthentik.io` callback Ingress to prevent redirect loops). Because Bifrost v2.9.2 enters setup-lock mode if `authConfig` is disabled without a setup token, `bifrost.authConfig.isEnabled: true` is bootstrapped from SOPS-encrypted `bifrost-admin-credentials` for defense-in-depth on `/api/*`, `bifrost.client.allowedOrigins` allowlists `https://bifrost.k8s.local`, and `/metrics` is whitelisted internally (`whitelistedRoutes: ["/metrics"]`) while blocked (`403`) on the external Ingress.
   - **Machine Inference API (Cluster-Internal):** Workloads (`openwebui`, `n8n`, `paperclip`) call `http://bifrost.apps.svc.cluster.local:8080/v1` directly over internal Kubernetes DNS—never through Authentik browser redirects—authenticating with scoped **Bifrost Virtual Keys** stored in SOPS-encrypted `bifrost-consumer-keys`:
     - `vk-openwebui` (`cae6a904-ecdd-4bd1-aba7-861e46ad9cde`): `$20/1M`, `200k TPM`, `60 RPM` — bound to `cloudflare-env`, `openrouter-env`, and Gemini `Free tier` (`weight: 1`) + `Paid Tier` (`weight: 0` standby).
     - `vk-n8n` (`a9b6284b-96ff-4bfd-a143-31420684245f`): `$10/1M`, `100k TPM`, `30 RPM` — bound to `cloudflare-env`, `openrouter-env`, and Gemini **`Free tier` only** (`99d41c3a-a390-40d5-a31b-9c2204d98343`) so headless workflows cannot spill over onto paid Gemini quota. Wired via `BIFROST_BASE_URL`/`BIFROST_API_KEY` env vars and live n8n `openAiApi` credential `"Bifrost AI Gateway (vk-n8n)"` (`PHNAADk5lX2YCUC8`), preserving legacy credentials for non-destructive rollback.
     - `vk-paperclip` (`eccb2a4e-46da-4a25-89d8-6651bb119287`): `$25/1M`, `300k TPM`, `60 RPM` — bound to `cloudflare-env`, `openrouter-env`, and Gemini `Free tier` (`weight: 1`) + `Paid Tier` (`weight: 0` standby). Wired declaratively via `paperclip-opencode-config` ConfigMap (`OPENCODE_CONFIG=/etc/paperclip-opencode/opencode.jsonc`) and `PAPERCLIP_OPENCODE_SMALL_MODEL=bifrost/cloudflare/@cf/zai-org/glm-4.7-flash` while leaving global `OPENAI_*` unset for `codex_local`/`claude_local` OAuth agents.
   - **Gemini Free → Paid Failover:** Provider `gemini` runs with `network_config.max_retries: 2` (`retry_backoff_initial: 500`, `retry_backoff_max: 3000`), `Free tier` at `weight: 1`, and `Paid Tier` (`ref: env.GEMINI_API_KEY`) at `weight: 0`. Verified live (`2026-12-21`) via `vk-paperclip` failing over with `number_of_retries=1` and `triggered_rotation=true` onto `Paid Tier` (`HTTP 200`).
   - Both `bifrost.client.enforceAuthOnInference: true` and `bifrost.plugins.governance.config.is_vk_mandatory: true` ensure unauthenticated inference calls are rejected (`401`).
3. **Zero Plaintext Secrets & Shared Postgres Reuse:**
   - `BIFROST_ENCRYPTION_KEY` (`bifrost-encryption-key`) and upstream provider API keys (`bifrost-provider-keys`) are managed exclusively as SOPS/Age-encrypted Secrets (templates in `apps/base/bifrost/`).
   - Bifrost reuses our standardized shared PostgreSQL instance (`postgres-service.apps.svc.cluster.local:5432`, database `bifrost`, existing `postgres-credentials` Secret) for both `configStore` and `logsStore`—adding zero database RAM overhead, requiring no new local host-path PV, and inheriting automated daily off-node backups (`apps/base/backups/`).
4. **Telemetry, User Attribution & Network Confinement:**
   - Built-in `telemetry`, `logging`, and `governance` plugins are enabled declaratively in Helm values.
   - OpenWebUI sets `ENABLE_FORWARD_USER_INFO_HEADERS=true` so `X-OpenWebUI-User-*` headers are captured by Bifrost's `logging` plugin for downstream spend/trace attribution in Phoenix (ADR-0008).
   - `apps/base/bifrost/networkpolicy.yaml` restricts Bifrost ingress strictly to Traefik (`ingress-nginx`), authorized AI consumer pods (`openwebui`, `n8n`, `paperclip`, `openclaw`, `hermes-agent`), and Prometheus, and restricts egress strictly to CoreDNS, shared PostgreSQL, Alloy/Phoenix observability, Tailscale `aibox` (`100.115.227.16/32`), and public HTTPS (`443`, blocking RFC1918/LAN/link-local CIDRs).

*(Scope boundary: Paperclip's local subscription CLI adapters—`claude_local` and `codex_local`—authenticate via provider OAuth subscription tokens directly to Anthropic/OpenAI CLI endpoints rather than static API keys. Paperclip receives `BIFROST_BASE_URL` and `BIFROST_API_KEY` without overriding global `OPENAI_BASE_URL`/`OPENAI_API_KEY` so existing Codex OAuth agents remain unaffected until OAuth gateway passthrough is evaluated.)*

## Security & Operational Consequences

- **Positive:** Eliminates raw LLM API key sprawl across apps; establishes a kernel-enforced LLM egress choke point aligned with ADR-0005; enforces per-app dollar/token budgets and cloud-to-local failover; secures Bifrost OSS's dashboard behind Authentik SSO without paying Enterprise license fees; preserves IBM ContextForge as an independent MCP trust boundary; adds only ~50–150 MiB steady-state RAM.
- **Negative:** Introduces a Tier-1 dependency in the API-key LLM inference path. Human access to `https://bifrost.k8s.local` requires Authentik (`apps/base/authentik`) to be running (fail-closed per ADR-0003). Virtual key budgets and routing fallbacks configured in the Bifrost UI live in the `bifrost` PostgreSQL database rather than Git YAML (backed up daily, but not pure GitOps unless exported to `config.json`).
- **Blast-Radius Impact:** If Bifrost goes down, proxied LLM calls fail closed with zero runaway spend while IBM ContextForge MCP tools and Paperclip subscription CLIs remain unaffected. If an app pod (`openwebui`, `n8n`, or `paperclip`) is compromised, the attacker obtains only a revocable, budget-capped Virtual Key—never raw upstream provider API keys.

## Verification / Failure Test

1. **HelmRelease & pod health check:**
   ```bash
   kubectl -n apps get helmrelease bifrost
   kubectl -n apps get deploy,svc,pods,ingress,networkpolicy -l app.kubernetes.io/name=bifrost
   kubectl -n apps exec deploy/bifrost -- wget -qO- http://127.0.0.1:8080/health
   ```
2. **Unauthenticated inference rejection (fail-closed negative test):**
   ```bash
   kubectl -n apps run bifrost-auth-test --rm -it --restart=Never \
     --labels="app=openwebui" --image=curlimages/curl -- \
     curl -i -s -X POST http://bifrost.apps.svc.cluster.local:8080/v1/chat/completions \
       -H "Content-Type: application/json" \
       -d '{"model":"openai/gpt-4o-mini","messages":[{"role":"user","content":"ping"}]}'
   # Expected: HTTP 401 Unauthorized (enforceAuthOnInference + is_vk_mandatory)
   ```
3. **Authentik ForwardAuth dashboard check (human UI negative test):**
   ```bash
   curl -kI https://bifrost.k8s.local/
   # Expected: HTTP 302 redirect to https://bifrost.k8s.local/outpost.goauthentik.io/start?rd=...
   # (or HTTP 502/503 fail-closed if Authentik is paused — never 200 OK unauthenticated)
   ```
4. **Plane separation & metrics verification:**
   ```bash
   # Verify MCP is disabled in Bifrost config and Prometheus scrapes /metrics:
   kubectl -n apps get cm bifrost-config -o jsonpath='{.data.config\.json}' | grep -E 'enforce_auth_on_inference|telemetry|governance'
   kubectl -n apps exec deploy/bifrost -- wget -qO- http://127.0.0.1:8080/metrics | head -n 20
   ```
