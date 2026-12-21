---
title: Authentik OIDC and RFC 8693 token exchange with Context Forge and Bifrost Gemini failover
author: Quinn
date: 2026-12-21
branch: main
id: l-567b7449
scope: repo
status: active
src: agent
touches:
  - AGENT_CONTEXT.md
  - apps/base/authentik/AI_CONTEXT.md
  - apps/base/authentik/README.md
  - apps/base/bifrost/AI_CONTEXT.md
  - apps/base/bifrost/README.md
  - apps/base/mcp-servers/AI_CONTEXT.md
  - apps/base/mcp-servers/README.md
  - apps/base/mcp-servers/contextforge/context-forge.yaml
  - apps/base/mcp-servers/kustomization.yaml
  - apps/base/paperclip/paperclip.yaml
---

## Decided
- Configured Bifrost Gemini Free->Paid failover with `Free tier` (`99d41c3a-a390-40d5-a31b-9c2204d98343`, `weight: 1`), `Paid Tier` (`d08f376b-b130-4263-ad20-1ef49c5f7890`, `weight: 0`, `ref: env.GEMINI_API_KEY`), and `gemini` provider `network_config.max_retries: 2` (`retry_backoff_initial: 500`, `retry_backoff_max: 3000`). Kept `vk-n8n` (`a9b6284b-96ff-4bfd-a143-31420684245f`, $10/1M, 100k TPM / 30 RPM) bound to Gemini `Free tier` only so headless workflows cannot spill over onto paid quota, while `vk-openwebui` (`cae6a904-ecdd-4bd1-aba7-861e46ad9cde`, $20/1M, 200k TPM / 60 RPM) and `vk-paperclip` (`eccb2a4e-46da-4a25-89d8-6651bb119287`, $25/1M, 300k TPM / 60 RPM) bind both keys for automatic retry rotation.
- Configured Paperclip OpenCode declaratively via `paperclip-opencode-config` ConfigMap mounted at `/etc/paperclip-opencode` with `OPENCODE_CONFIG=/etc/paperclip-opencode/opencode.jsonc` and `PAPERCLIP_OPENCODE_SMALL_MODEL=bifrost/cloudflare/@cf/zai-org/glm-4.7-flash` in `apps/base/paperclip/paperclip.yaml`, leaving global `OPENAI_*` unset so `codex_local`/`claude_local` OAuth agents stay untouched. Created n8n `openAiApi` credential `Bifrost AI Gateway (vk-n8n)` (`PHNAADk5lX2YCUC8`) pointing to `http://bifrost.apps.svc.cluster.local:8080/v1` while leaving legacy credentials intact for rollback.
- Wired Authentik 2026.8.3 OIDC (`IBM Context Forge`, `client_id: context-forge`, RS256) into IBM Context Forge v1.1.3 (`apps/base/mcp-servers/contextforge/context-forge.yaml`, SOPS secret `apps/base/mcp-servers/contextforge/context-forge-oidc.secret.enc.yaml`) with `AUTH_REQUIRED=true`, `MCP_REQUIRE_AUTH=true`, `SSO_API_TOKEN_AUTH_ENABLED=true`, `trusted_for_api_auth=true`, `api_audience=context-forge`, `OAUTH_TOKEN_BACKEND=database`, and `OAUTH_TOKEN_RETRIEVAL_ENABLED=true`. Added `hostAliases` (`auth.k8s.local` -> `10.101.2.148`, `ingress-nginx-controller` ClusterIP inside `SSRF_ALLOWED_NETWORKS` `10.96.0.0/12`) and `/auth/sso` + `/oauth` ingress paths to `context-forge:4444`.
- Scoped privileged Context Forge Virtual Servers, Gateways, and Tools (`Kubernetes MCP`, `Postgres MCP`, `n8n MCP`, `Azure Small MCP`) to `visibility=team` owned by `homelab-admins` (`db21ffff93c943b5b37f2daa09e3b92c`) and `ClickUp MCP` to `mcp-operators` (`cb74bb2dd8844a6b9801267d12feebf7`), mapped from Authentik groups via `team_mapping` (`mcp-readonly` -> `a447ecfcc9c04c6ba2570d226e16b9f7`). Enabled RFC 8693 `urn:ietf:params:oauth:grant-type:token-exchange` on Authentik with ownerless Actor `context-forge-gateway` targeting `context-forge-mcp-downstream`.

## Tried and ruled out
- Mounting a read-only ConfigMap `subPath` inside `/paperclip/.config/opencode/opencode.jsonc`: Paperclip's image entrypoint runs `chown` across `/paperclip` as root before dropping to `node`, which would fail on a read-only mount inside `/paperclip`; mounting at `/etc/paperclip-opencode` with `OPENCODE_CONFIG` avoids touching `/paperclip` ownership.
- Using Authentik's default `email` OAuth ScopeMapping (`goauthentik.io/providers/oauth2/scope-email`): it emits `"email_verified": False`, which causes Context Forge external-IdP / SSO verification to reject users (`email_unverified`); replaced on homelab OIDC providers with custom ScopeMapping `Homelab OAuth Mapping: OpenID email (verified)`.
- Leaving `OAuth2Provider.grant_types = []` in Authentik 2026.8.3: Authentik rejects `grant_type=urn:ietf:params:oauth:grant-type:token-exchange` with HTTP 400 `Invalid grant_type for provider` until `urn:ietf:params:oauth:grant-type:token-exchange` is explicitly listed in `grant_types` and `jwt_federation_providers` links source -> target providers.
- Keeping Context Forge Virtual Servers as `visibility=public` with `team_id=NULL`: even when `mcp-readonly` maps to `platform_viewer`, public Virtual Servers remained callable (`200 OK`) until switched to `visibility=team` owned by `homelab-admins` / `mcp-operators`, after which restricted callers receive `403 Access denied`.
- Leaving Bifrost `gemini` provider `network_config.max_retries` at its default `0`: `Paid Tier` (`weight: 0`) is never attempted on failure until `max_retries >= 1`.

## Watch out
- In the code: `apps/base/paperclip/paperclip.yaml`, `apps/base/mcp-servers/contextforge/context-forge.yaml`, `apps/base/mcp-servers/contextforge/context-forge-oidc.secret.enc.yaml`, `apps/base/mcp-servers/kustomization.yaml`, `docs/adr/0004-dedicated-ai-gateway.md`, `docs/adr/0006-mcp-governance-and-identity-propagation.md`.
- Context Forge's `hostAliases` entry pins `auth.k8s.local` to `ingress-nginx-controller` ClusterIP `10.101.2.148`; if the ingress Service is ever recreated with a new ClusterIP, update `hostAliases` in `context-forge.yaml` so server-to-server OIDC/JWKS/token-exchange calls keep matching `http://auth.k8s.local/application/o/context-forge/`.
- OpenWebUI's existing MCP connections in `openwebui_db` still carry `auth_type: "none"`; now that `AUTH_REQUIRED=true` on Context Forge, OpenWebUI users must either sign into OpenWebUI via Authentik OIDC (`openwebui` provider, already federated on `context-forge`) with MCP `auth_type: "system_oauth"` / `oauth_2.1`, or configure a scoped bearer token.
