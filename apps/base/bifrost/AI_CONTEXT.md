# AI Context: Bifrost OSS (LLM Inference Plane)

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Dedicated **LLM-only AI Gateway** (`ADR-0004`) handling multi-provider routing, cloud-to-local failover, scoped per-app Virtual Keys, token/dollar budgets, request logging, and Prometheus telemetry.

**Strict Plane Separation:** Bifrost handles **LLM inference only** (`bifrost.mcp.enabled: false`). All MCP & tool governance remains exclusively in **IBM ContextForge** (`apps/base/mcp-servers/contextforge/`, `ADR-0006`).

## Architecture

- **Type:** Flux `HelmRelease` (`maximhq/bifrost`, chart `2.1.54`)
- **Image:** `docker.io/maximhq/bifrost:v2.9.2` (pinned multi-arch OSS tag)
- **Namespace:** `apps`
- **Internal Service URL:** `http://bifrost.apps.svc.cluster.local:8080` (OpenAI-compatible `/v1`)
- **Admin UI URL:** `https://bifrost.k8s.local` (behind Authentik ForwardAuth)
- **Node:** `quinn-hpprobook430g6` (co-located with `postgres-service`, `openwebui`, `n8n`, `traefik`, `authentik`)
- **Storage:** Shared PostgreSQL (`postgres-service.apps.svc.cluster.local:5432`, database `bifrost`, via `postgres-credentials`) — no dedicated PVC needed
- **Resources:** Requests `100m` CPU / `128Mi` RAM; Limits `1000m` CPU / `512Mi` RAM

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Kustomize resource list (includes SOPS-encrypted `bifrost-secrets.secret.enc.yaml` and `bifrost-consumer-keys.secret.enc.yaml`) |
| `helm-release.yaml` | Flux HelmRelease with pinned tag, shared Postgres, probes, metrics, and declarative `telemetry`/`logging`/`governance` plugins |
| `ingress.yaml` | Authentik ForwardAuth Ingress (`bifrost`) + unauthenticated `/outpost.goauthentik.io` callback Ingress (`bifrost-authentik-outpost`) |
| `networkpolicy.yaml` | Calico-enforced baseline NetworkPolicy (ingress from Traefik/AI consumers/Prometheus; egress to DNS/Postgres/OTel/aibox/public HTTPS 443) |
| `bifrost-secrets.secret.yaml.template` | SOPS template for `bifrost-encryption-key` and `bifrost-provider-keys` |
| `bifrost-consumer-keys.secret.yaml.template` | SOPS template for `bifrost-consumer-keys` (`VK_OPENWEBUI`, `VK_N8N`, `VK_PAPERCLIP`) |

## Key Configuration

- **Auth Split:**
  - Human UI (`https://bifrost.k8s.local`) requires Authentik ForwardAuth (fails closed if Authentik is paused/unavailable), plus Bifrost v2.9+ admin auth (`bifrost-admin-credentials`, SOPS-encrypted) for defense-in-depth on `/api/*`.
  - Machine inference (`http://bifrost.apps.svc.cluster.local:8080/v1`) bypasses Ingress/Authentik and requires Bifrost Virtual Keys (`enforceAuthOnInference: true`, `plugins.governance.config.is_vk_mandatory: true`).
  - `/metrics` is whitelisted internally for Prometheus (`NetworkPolicy`-confined) and blocked (`403`) on the external Ingress.
- **Plugins Enabled Declaratively:** `telemetry` (`/metrics` scraped via `prometheus.io/scrape: "true"` pod annotations), `logging` (captures `X-OpenWebUI-User-*` & `X-authentik-username` headers), `governance` (mandatory Virtual Keys).
- **Virtual Keys & Gemini Failover (2026-12-21):**
  - `vk-openwebui` (`$20/1M`, 200k TPM / 60 RPM) and `vk-paperclip` (`$25/1M`, 300k TPM / 60 RPM) bind Gemini `Free tier` (`weight: 1`) + `Paid Tier` (`weight: 0`, `ref: env.GEMINI_API_KEY`) with `gemini` provider `network_config.max_retries: 2` for transparent Free → Paid failover.
  - `vk-n8n` (`$10/1M`, 100k TPM / 30 RPM) binds Gemini **`Free tier` only** (`99d41c3a-a390-40d5-a31b-9c2204d98343`) so headless workflows cannot spill over onto paid Gemini quota.
- **MCP Disabled:** `bifrost.mcp.enabled: false`.
- **Graceful Shutdown:** `terminationGracePeriodSeconds: 60` with `sleep 15` `preStop` hook for SSE streaming drain.

## Dependencies

- **Depends on:** `HelmRepository/bifrost` (`apps/base/sources/`), shared `postgres-service` (`bifrost` DB + `postgres-credentials`), `bifrost-encryption-key` Secret, `authentik` (for human dashboard login), `bifrost-tls` Secret (for HTTPS UI)
- **Depended on by:** `openwebui`, `n8n`, `paperclip` (and paused `openclaw` / `hermes-agent` when resumed)

## Modification Notes

- Never enable `bifrost.mcp.enabled` (violates ADR-0004 / ADR-0006 plane separation).
- Never commit plaintext secrets; encrypt copies of the `*.secret.yaml.template` files with `sops -e -i` as `*.secret.enc.yaml`.
- Keep `bifrost.client.allowedOrigins` aligned with the Admin UI hostname whenever `bifrost.authConfig.isEnabled: false`.
- Keep `/outpost.goauthentik.io` on its own Ingress (`bifrost-authentik-outpost`) without `auth-url` to prevent ForwardAuth redirect loops.
