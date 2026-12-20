# ADR-0003: Centralized Identity & SSO with Authentik

- **Status:** `Accepted`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/authentik/authentik-deployment.yaml`, `apps/base/authentik/authentik-configmap.yaml`, `apps/base/authentik/authentik-secrets.secret.enc.yaml`, `apps/base/kustomization.yaml`, `docs/SECURITY.md`

---

## Context & Problem Statement

Every self-hosted homelab service ships its own local user table, static admin password, or no authentication at all (`openwebui`, `grafana`, `n8n`, `context-forge`, `paperclip`, `pgadmin`, `prometheus`). Managing separate credentials per app creates password sprawl, leaves internal HTTP dashboards (`prometheus.k8s.local`, `mcp.k8s.local`) either wide open on the LAN or protected by weak shared Basic Auth, and provides no unified OIDC/JWT issuer for downstream AI/MCP identity propagation (ADR-0006).

## Decision Drivers

- **Security:** Single OIDC/OAuth2/SAML identity provider with centralized MFA, session revocation, forward-auth for apps lacking native OIDC, and auditable login trails.
- **Blast Radius:** Must integrate cleanly with existing Kubernetes Ingress (Traefik NGINX-compat annotations) without requiring a separate API gateway just for human SSO.
- **GitOps Compatibility:** Manifest-driven Deployment backed by existing shared `postgres-service` (`authentik` DB) and `redis`, with SOPS-encrypted bootstrap secrets (`authentik-secrets.secret.enc.yaml`).
- **Homelab RAM/CPU Limits:** Must run on `quinn-hpprobook430g6` alongside the AI/observability stack (Authentik server + worker request 256Mi each, capped at 2Gi / 1Gi).
- **Cost & Licensing:** Self-hosted OSS with no seat limits or paywalled OIDC/RBAC features.

## Considered Options

- **Option 1: Authentik (Embedded Outpost Mode) (Chosen)**
  - *Pros:* Full OIDC, OAuth2, SAML, and native forward-auth (`auth-url`) outpost embedded directly in the server container (no extra outpost Deployment); reuses existing shared PostgreSQL and Redis; rich Blueprints/flow engine for MFA and group claims; active upstream (`ghcr.io/goauthentik/server:2025.12.0`; upgrade sequentially via `2026.2` → `2026.4` → `2026.6` → `2026.8.3` since Authentik forbids major version skips).
  - *Cons:* Python/Go two-pod footprint (`authentik-server` + `authentik-worker`) consumes ~512Mi–1.5Gi RAM at rest; most provider/application/flow configuration happens in the Authentik GUI unless exported as Blueprints (partial GitOps gap).
- **Option 2: Keycloak**
  - *Pros:* Enterprise standard for OIDC/OAuth2 and fine-grained token exchange/scopes.
  - *Cons:* JVM memory footprint is heavier on a constrained homelab node; no native embedded forward-auth proxy (requires deploying `oauth2-proxy` alongside it for legacy apps).
- **Option 3: Authelia**
  - *Pros:* Ultra-lightweight Go binary (~50Mi RAM) and 100% YAML/GitOps-configured.
  - *Cons:* Less mature as a full-featured enterprise OAuth2/OIDC provider for machine-to-machine tokens, custom claims, and multi-client AI/MCP governance compared to Authentik.
- **Option 4: Per-App Local Auth**
  - *Pros:* Zero extra RAM.
  - *Cons:* Unacceptable credential sprawl, no central revocation, and no standard JWT issuer for AI Gateway (ADR-0004) or MCP governance (ADR-0006).

## Decision Outcome

**Chosen option:** **Authentik (`apps/base/authentik/`, embedded outpost mode)**

Authentik is the cluster's designated centralized Identity Provider for human SSO, Ingress forward-auth, and OIDC/JWT issuance across homelab services. It runs as `authentik-server` + `authentik-worker` pinned to `quinn-hpprobook430g6`, reusing `postgres-service` (`authentik` database) and `redis` with SOPS-encrypted secrets (`authentik-secrets.secret.enc.yaml`).

**Current operational posture (transparent repo state):**
- Authentik is enabled in `apps/base/kustomization.yaml` (`- ./authentik`) and actively provides Ingress ForwardAuth for the Bifrost AI Gateway Admin UI (`https://bifrost.k8s.local`, ADR-0004).
- Services that have not yet migrated to Authentik OIDC continue using built-in auth (`WEBUI_AUTH=true` in OpenWebUI, `PAPERCLIP_DEPLOYMENT_MODE=authenticated` in Paperclip) while Authentik serves as the ForwardAuth and future OIDC/JWT plane for ADR-0006.

## Security & Operational Consequences

- **Positive:** One identity plane for both human SSO (browser forward-auth + OIDC) and short-lived OAuth2/JWT tokens for AI/MCP tooling; instant single-point user revocation.
- **Negative:** Authentik becomes a Tier-0 dependency—if `authentik-server`, `postgres-service`, or `redis` goes down, forward-auth protected ingresses fail closed. GUI-configured flows/providers can drift from Git unless codified as Authentik Blueprints mounted via ConfigMap.
- **Blast-Radius Impact:** Compromise of Authentik admin or `AUTHENTIK_SECRET_KEY` compromises every federated application. Keep `authentik-secrets.secret.enc.yaml` SOPS-encrypted, restrict access to `postgres-service`, and isolate `authentik` with Calico policies (ADR-0005).

## Verification / Failure Test

1. **Readiness & OIDC discovery check (once enabled in `apps/base/kustomization.yaml`):**
   ```bash
   kubectl -n apps get deploy authentik-server authentik-worker
   curl -sf http://auth.k8s.local/-/health/ready/
   curl -sf http://auth.k8s.local/application/o/<app-slug>/.well-known/openid-configuration | jq .issuer
   ```
2. **Fail-closed negative test:** Request a forward-auth protected Ingress URL without a session cookie and verify an HTTP `302`/`401` redirect to Authentik rather than `200 OK` from the backend.
3. **Failure recovery check:** Temporarily scale `authentik-server` to `0` and confirm protected endpoints fail closed (HTTP `500`/`503`) rather than failing open.
