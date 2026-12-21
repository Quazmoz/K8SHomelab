# AI Context: Authentik Identity Provider

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Self-hosted identity provider (IdP) and SSO platform. Provides forward-auth for ingress-protected services.

## Architecture

- **Type:** Two Deployments (server + worker)
- **Image:** `ghcr.io/goauthentik/server:2026.8.3`
- **Namespace:** `apps`
- **Server Ports:** 9000 (HTTP), 9443 (HTTPS)
- **Node:** `quinn-hpprobook430g6` (both)
- **Storage:** 2Gi PVC (`authentik-media-pvc`, `local-storage`)
- **URL:** `http://auth.k8s.local`

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `authentik-deployment.yaml` | Server + Worker Deployments + Services |
| `authentik-pvc.yaml` | 2Gi media PVC |
| `authentik-configmap.yaml` | ConfigMap with env vars |
| `authentik-secrets.secret.enc.yaml` | SOPS-encrypted Secret (SECRET_KEY, AUTHENTIK_POSTGRESQL__PASSWORD) |
| `authentik-secrets.yaml.template` | Template showing secret structure (for reference) |

## Key Configuration

- Server: `AUTHENTIK_POSTGRESQL__HOST=postgres-service.apps.svc.cluster.local`
- Server: `AUTHENTIK_REDIS__HOST=redis.apps.svc.cluster.local`
- Worker runs the same image with `worker` command
- Secrets are SOPS-encrypted

## Dependencies

- **Depends on:** PostgreSQL (`authentik` database), Redis (session/cache backend)
- **Depended on by:** Bifrost Admin UI (ForwardAuth), IBM Context Forge (OIDC SSO, external API JWT validation, group-to-team RBAC, RFC 8693 `actor_token` delegation via `context-forge-gateway` Actor), OpenWebUI (OIDC provider `openwebui` federated on `context-forge`)

## Modification Notes

- Secrets are SOPS-encrypted — use `sops` CLI to edit `authentik-secrets.secret.enc.yaml`
- The `.yaml.template` file shows secret structure for reference
- Both server and worker share the same ConfigMap and secrets
- Forward-auth is configured via NGINX ingress annotations on protected services (not here)
- OIDC providers (`IBM Context Forge`, `IBM Context Forge MCP Downstream`, `OpenWebUI`) use custom ScopeMapping `Homelab OAuth Mapping: OpenID email (verified)` (`email_verified: True`) and explicit `grant_types` including `urn:ietf:params:oauth:grant-type:token-exchange` for RFC 8693 delegation
- The `authentik` Ingress rewrites `/realms/<slug>/.well-known/openid-configuration` → `/application/o/<slug>/.well-known/openid-configuration` so Keycloak-path OIDC clients (like `context-forge-web-ui` BFF) discover Authentik natively
- `authentik-oidc-patch` ConfigMap (`PYTHONPATH=/etc/authentik-patch`) strips `nonce`/`at_hash` inside `IDToken.to_access_token()` while preserving `nonce` on ID tokens (`to_jwt`) so Context Forge v1.1.3 accepts Authentik authorization-code access tokens without weakening ID-token replay rejection
- Configuration of auth flows, providers, groups (`homelab-admins`, `mcp-operators`, `mcp-readonly`), and applications happens in the Authentik GUI / `ak shell`
