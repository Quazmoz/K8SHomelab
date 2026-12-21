# ADR-0006: MCP Governance, Identity Propagation & Confused Deputy Mitigation

- **Status:** `Accepted`
- **Date:** 2026-12-21
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/mcp-servers/contextforge/context-forge.yaml`, `apps/base/mcp-servers/contextforge/context-forge-oidc.secret.enc.yaml`, `apps/base/mcp-servers/contextforge/kubernetes-mcp-server.yaml`, `apps/base/mcp-servers/contextforge/postgres-mcp.yaml`, `apps/base/mcp-servers/contextforge/groupme-netpol.yaml`, `apps/base/authentik/`, `docs/MCP_SECURITY_SHOWCASE.md`

---

## Context & Problem Statement

All homelab MCP tools are already consolidated behind **IBM Context Forge v1.1.3** (`apps/base/mcp-servers/contextforge/context-forge.yaml`) with active SSRF protection (`SSRF_ALLOWED_NETWORKS=["10.96.0.0/12", "10.244.0.0/16"]`), read-only `kubernetes-mcp-server` (`v0.2.0`), and read-only `postgres-mcp` (`bytebase/dbhub:2.3.0`). However, auditing the live manifests exposes four concrete governance gaps:

1. **Unauthenticated gateway boundary:** `context-forge.yaml` currently runs with `AUTH_REQUIRED: "false"`. Any caller reaching `context-forge:4444` (or `http://mcp.k8s.local`) can invoke registered Virtual Servers without verified identity.
2. **Classic Confused Deputy via static backend keys:** Context Forge holds shared static credentials (`CLICKUP_API_KEY`, `N8N_MCP_TOKEN`, `AZURE_CLIENT_SECRET`), and only GroupMe currently forwards per-user credentials via `X-Upstream-Authorization`. A low-privilege agent or prompt-injected chat session calling Context Forge inherits the gateway's full static backend authority.
3. **Database superuser over-privilege:** `postgres-mcp.yaml` connects to all 6 databases (`postgres`, `openwebui_db`, `context_forge`, `grafana_db`, `groupme_tokens`, `azure_mcp_go`) using the **`postgres` superuser** (`POSTGRES_PASSWORD`), relying purely on DBHub's application-layer `readonly = true` flag—including read access to `groupme_tokens` and `context_forge` auth tables.
4. **Incomplete backend isolation:** `kubernetes-mcp-server` and `postgres-mcp` have no ingress `NetworkPolicy` restricting callers exclusively to `context-forge`, and `groupme-netpol.yaml` still allows direct ingress from `openwebui` and `n8n`.

## Decision Drivers

- **Security (Confused Deputy):** Downstream tools must act with the **calling principal's** authorized scope—never the ambient authority of a shared gateway or pod superuser.
- **Separation of Duties:** Strictly decouple **Kubernetes RBAC** (pod-to-apiserver authority) from **Tool/MCP RBAC** (human/agent-to-tool authority).
- **Blast Radius:** A compromised MCP server pod must have zero Kubernetes API access (except `kubernetes-mcp-server`, strictly read-only without `secrets`) and zero network path outside its single target backend.
- **GitOps Compatibility:** Enforce RBAC, PostgreSQL roles, pod security contexts, and NetworkPolicies declaratively in `apps/base/mcp-servers/contextforge/` and `apps/base/postgres/`.
- **Homelab RAM/CPU Limits:** Build on the already-deployed IBM Context Forge (`v1.1.3`) and Authentik (ADR-0003)—do not introduce a second policy engine cluster (e.g., standalone OPA control plane) unless Context Forge scopes prove insufficient.

## Considered Options

- **Option 1: Two-Plane Governance — K8s RBAC Isolation + Authentik OIDC/JWT Passthrough via IBM Context Forge (Chosen)**
  - *Pros:* Reuses existing IBM Context Forge (`DEFAULT_PASSTHROUGH_HEADERS`, Virtual Servers) and Authentik (ADR-0003); cleanly separates pod identity from user/agent tool identity; zero extra RAM beyond enabling Authentik; enforces defense-in-depth at both Context Forge (JWT + Virtual Server ACLs) and the backend (dedicated least-privilege DB role, per-user upstream tokens, K8s ClusterRole).
  - *Cons:* Requires re-enabling Authentik (ADR-0003) and issuing distinct OIDC clients/service tokens for OpenWebUI, n8n, and Paperclip; SaaS backends that only support a single personal API key (e.g., ClickUp) still need narrow Virtual Server scoping and write-tool separation because upstream per-user OAuth is not available.
- **Option 2: Static Shared Gateway Keys + Application-Only Flags (Status Quo)**
  - *Pros:* Simplest to wire up (`AUTH_REQUIRED: "false"`).
  - *Cons:* Leaves the Confused Deputy vulnerability wide open—any prompt-injected agent can query `groupme_tokens` via `postgres-mcp` or trigger arbitrary n8n/ClickUp actions under shared admin credentials.
- **Option 3: Direct Agent-to-MCP Connections (Remove Context Forge)**
  - *Pros:* One fewer hop.
  - *Cons:* Reverts to credential/endpoint sprawl across OpenWebUI, n8n, and Paperclip, loses central SSRF filtering, and eliminates single-point MCP audit logging (ADR-0008).

## Decision Outcome

**Chosen option:** **Two-Plane Governance (K8s RBAC vs. Tool/MCP RBAC) with Authentik OIDC, Team-Scoped Virtual Servers & RFC 8693 Token Delegation**

### Implemented Controls (Enforced Live — 2026-12-21)

1. **Authentik 2026.8.3 OIDC Integration & Mandatory Auth (`apps/base/mcp-servers/contextforge/context-forge.yaml`):**
   - Enabled `AUTH_REQUIRED="true"`, `MCP_REQUIRE_AUTH="true"`, `SSO_ENABLED="true"`, `SSO_AUTO_CREATE_USERS="true"`, and `SSO_API_TOKEN_AUTH_ENABLED="true"` on IBM Context Forge (`v1.1.3`), backed by SOPS-encrypted `context-forge-oidc` (`apps/base/mcp-servers/contextforge/context-forge-oidc.secret.enc.yaml`).
   - Provisioned Authentik OIDC Provider & Application `IBM Context Forge` (`slug: context-forge`, `client_id: context-forge`, RS256 via `authentik Self-signed Certificate`, `sub_mode: user_email`, custom verified `email` scope mapping returning `email_verified: true` because Authentik's default mapping returns `false`).
   - Added `hostAliases` (`auth.k8s.local` → `10.101.2.148`, `ingress-nginx-controller` ClusterIP inside `SSRF_ALLOWED_NETWORKS` `10.96.0.0/12`) so browser SSO and in-cluster OIDC/RFC 8693 requests share one canonical issuer (`http://auth.k8s.local/application/o/context-forge/`), and routed `/auth/sso` and `/oauth` on `context-forge-ingress` directly to `context-forge:4444`.
   - Enabled `trusted_for_api_auth=true` and `api_audience="context-forge"` on the `authentik` SSO provider so Context Forge validates external Authentik RS256 Bearer JWTs directly via JWKS without weakening audience verification.
2. **Group-to-Role & Group-to-Team RBAC Mapping:**
   - Authentik groups map automatically to Context Forge roles (`SSO_GENERIC_ROLE_MAPPINGS`, `SSO_GENERIC_GROUPS_CLAIM="groups"`, `SSO_GENERIC_DEFAULT_ROLE="platform_viewer"`) and teams (`team_mapping` on `sso_providers`):
     - `homelab-admins` / `authentik Admins` → `platform_admin` + `homelab-admins` team (`db21ffff93c943b5b37f2daa09e3b92c`, `owner`)
     - `mcp-operators` → `developer` + `mcp-operators` team (`cb74bb2dd8844a6b9801267d12feebf7`, `member`)
     - `mcp-readonly` → `platform_viewer` + `mcp-readonly` team (`a447ecfcc9c04c6ba2570d226e16b9f7`, `member`)
   - Scoped privileged Virtual Servers, Gateways, and Tools to `visibility="team"`: `Kubernetes MCP`, `Postgres MCP`, `n8n MCP`, and `Azure Small MCP` belong to `homelab-admins`; `ClickUp MCP` belongs to `mcp-operators`; `GroupMe MCP` remains `public` because it requires per-user `X-Upstream-Authorization` passthrough.
3. **Per-User OAuth Storage & RFC 8693 (`actor_token`) Token Delegation:**
   - Enabled `OAUTH_TOKEN_BACKEND="database"`, `OAUTH_TOKEN_RETRIEVAL_ENABLED="true"`, and `OAUTH_DISCOVERY_ENABLED="true"` on Context Forge.
   - Configured Authentik `2026.8.3` with `grant_types=["authorization_code", "refresh_token", "client_credentials", "urn:ietf:params:oauth:grant-type:token-exchange"]`, an ownerless gateway `Actor` (`context-forge-gateway`, `parent=None`), and a federated downstream OAuth2 provider (`IBM Context Forge MCP Downstream`, `client_id: context-forge-mcp-downstream`, `jwt_federation_providers=[IBM Context Forge]`).
   - Provisioned an Authentik OIDC provider for `OpenWebUI` (`client_id: openwebui`, federated on `IBM Context Forge.jwt_federation_providers`) so OpenWebUI (`v0.14.3`) can pass user Authentik OAuth tokens to Context Forge via `auth_type: "system_oauth"` (or `oauth_2.1`), with scope `openid profile email` and RFC 8693 audience exchange when calling Context Forge (`aud: context-forge`).

### Remaining Follow-Up Hardening (Deferred to Dedicated Episodes)

4. **Plane 1 — Kubernetes Pod & Calico Isolation (ADR-0005, untouched in Episode 3):**
   - Set `automountServiceAccountToken: false` on non-K8s MCP pods and enforce Calico ingress `NetworkPolicy` permitting TCP ingress exclusively from `app: context-forge` (out of scope for this rollout per guardrails).
5. **Database Least Privilege (`postgres-mcp`):**
   - Replace the `postgres` superuser in `apps/base/mcp-servers/contextforge/postgres-mcp.yaml` with a dedicated PostgreSQL role (`mcp_readonly`) granted `SELECT` only on non-sensitive schemas/tables.

## Security & Operational Consequences

- **Positive:** Eliminates unauthenticated MCP access, closes the `postgres` superuser exposure, prevents Confused Deputy privilege escalation across users/agents, and produces attributable `sub` → `tool` audit trails (ADR-0008).
- **Negative:** Adds OIDC token lifecycle management (short-lived JWT refresh for OpenWebUI, n8n, and Paperclip) and requires maintaining a PostgreSQL role-grant migration script in `apps/base/postgres/`.
- **Blast-Radius Impact:** If an agent is prompt-injected, it is confined to its own Authentik scopes and read-only Virtual Server; if `postgres-mcp` is compromised at the OS level, PostgreSQL itself blocks `INSERT/UPDATE/DELETE` and sensitive-table `SELECT`s, and Calico blocks lateral movement.

## Verification / Failure Test

1. **Unauthenticated rejection test (verified live 2026-12-21):**
   ```bash
   curl -i -X POST http://mcp.k8s.local/servers/615c1abfec6a4a588872c4d8f336a22d/mcp \
     -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
   # Verified: HTTP 401 {"detail":"Authentication required for MCP endpoints"}
   ```
2. **Two-user Confused Deputy / RBAC test (verified live 2026-12-21):**
   - **Admin (`quinn.admin@homelab.lan`, Authentik group `homelab-admins` → `platform_admin` + `homelab-admins` team):** `tools/call` `kubernetes-mcp-namespaces-list` on `/servers/615c1abfec6a4a588872c4d8f336a22d/mcp` → **HTTP 200 Allowed**, logged with `user_id: "quinn.admin@homelab.lan"`.
   - **Restricted viewer (`mcp.viewer@homelab.lan`, Authentik group `mcp-readonly` → `platform_viewer` + `mcp-readonly` team):** identical `tools/call` on Kubernetes MCP and `tools/list` on Postgres MCP → **HTTP 403 `{"detail":"Access denied"}`**, logged with `user_email: "mcp.viewer@homelab.lan"`.
3. **RFC 8693 (`actor_token`) Token Delegation test (verified live 2026-12-21):**
   - `POST http://auth.k8s.local/application/o/token/` with `grant_type=urn:ietf:params:oauth:grant-type:token-exchange`, `subject_token=<quinn-admin JWT>`, `actor_token=<context-forge-gateway Actor JWT>`, `audience=context-forge-mcp-downstream` → **HTTP 200** returning an RS256 JWT carrying `sub: "quinn.admin@homelab.lan"`, `act: {"sub": "context-forge-gateway@homelab.lan"}`, `aud: "context-forge-mcp-downstream"`, and `groups: ["homelab-admins"]`, audited in Authentik as `token_exchange`.
4. **K8s Secret denial test:** Ask `kubernetes-mcp-server` (or `kubectl auth can-i get secrets --as=system:serviceaccount:apps:kubernetes-mcp-server -A`) and confirm `no`.
