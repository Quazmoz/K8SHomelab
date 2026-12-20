# ADR-0006: MCP Governance, Identity Propagation & Confused Deputy Mitigation

- **Status:** `Proposed`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/mcp-servers/contextforge/context-forge.yaml`, `apps/base/mcp-servers/contextforge/kubernetes-mcp-server.yaml`, `apps/base/mcp-servers/contextforge/postgres-mcp.yaml`, `apps/base/mcp-servers/contextforge/groupme-netpol.yaml`, `docs/MCP_SECURITY_SHOWCASE.md`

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

**Proposed option:** **Two-Plane Governance (K8s RBAC vs. Tool/MCP RBAC) with OAuth2/JWT Identity Propagation**

1. **Plane 1 — Kubernetes RBAC & Pod Isolation (Infrastructure Boundary):**
   - Set `automountServiceAccountToken: false` on every MCP server that does not talk to the Kubernetes API (`postgres-mcp`, `azure-mcp-go`, `clickup-mcp-server`, `groupme-backend`, `context-forge`).
   - Retain `kubernetes-mcp-cluster-reader` (`get`/`list`/`watch` only, explicit exclusion of `secrets` and `events` with sensitive annotations if needed) + `read_only = true` + `readOnlyRootFilesystem: true` + `drop: [ALL]` on `kubernetes-mcp-server`.
   - Enforce Calico ingress `NetworkPolicy` (ADR-0005) on **all** MCP backends permitting TCP ingress **exclusively** from `app: context-forge` (removing direct `openwebui`/`n8n` bypasses from `groupme-netpol.yaml`).
2. **Plane 2 — Tool/MCP RBAC & OAuth2/JWT Propagation (Identity Boundary):**
   - Enable `AUTH_REQUIRED: "true"` on `context-forge` and integrate with **Authentik OIDC** (ADR-0003) so every call carries a short-lived, audience-scoped JWT (`aud: context-forge`, `sub`, `groups`).
   - Issue **distinct non-human identities** per orchestrator (`svc-openwebui`, `svc-n8n`, `svc-paperclip-growth`, `svc-paperclip-ops`) rather than sharing one admin JWT.
   - Partition Context Forge **Virtual Servers by trust tier**: read-only diagnostic tools (K8s read, Postgres read) separated from write-capable SaaS/workflow tools (n8n triggers, ClickUp writes, GroupMe sends). Write-capable Virtual Servers require explicit scopes and, for autonomous agents, Paperclip HITL approval (ADR-0007).
   - **Confused Deputy mitigation:** Propagate caller identity (`Authorization` / `X-Upstream-Authorization` / OAuth2 On-Behalf-Of token exchange where supported) so upstream backends authorize against the **originating user/agent**, not the gateway's identity.
3. **Database Least Privilege (`postgres-mcp`):**
   - Replace the `postgres` superuser in `apps/base/mcp-servers/contextforge/postgres-mcp.yaml` with a dedicated PostgreSQL role (`mcp_readonly`) granted `CONNECT` + `USAGE` + `SELECT` **only** on non-sensitive schemas/tables—explicitly denying `groupme_tokens`, `context_forge` credential tables, and `authentik` secrets even if DBHub's `readonly = true` flag is bypassed.

## Security & Operational Consequences

- **Positive:** Eliminates unauthenticated MCP access, closes the `postgres` superuser exposure, prevents Confused Deputy privilege escalation across users/agents, and produces attributable `sub` → `tool` audit trails (ADR-0008).
- **Negative:** Adds OIDC token lifecycle management (short-lived JWT refresh for OpenWebUI, n8n, and Paperclip) and requires maintaining a PostgreSQL role-grant migration script in `apps/base/postgres/`.
- **Blast-Radius Impact:** If an agent is prompt-injected, it is confined to its own Authentik scopes and read-only Virtual Server; if `postgres-mcp` is compromised at the OS level, PostgreSQL itself blocks `INSERT/UPDATE/DELETE` and sensitive-table `SELECT`s, and Calico blocks lateral movement.

## Verification / Failure Test

1. **Unauthenticated rejection test (negative test):**
   ```bash
   curl -i -X POST http://mcp.k8s.local/servers/615c1abfec6a4a588872c4d8f336a22d/mcp \
     -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
   # Expected: HTTP 401 Unauthorized (never 200)
   ```
2. **Confused Deputy / scope-escalation test:** Present a read-only agent JWT (`groups: ["mcp-readonly"]`) to a write-capable Virtual Server (e.g., n8n or GroupMe send) and verify HTTP `403 Forbidden`.
3. **PostgreSQL DB-level privilege test:** Connect as `mcp_readonly` and verify `SELECT * FROM groupme_tokens...` and `CREATE TABLE test(id int);` both fail with PostgreSQL `permission denied` (independent of DBHub's TOML flag).
4. **K8s Secret denial test:** Ask `kubernetes-mcp-server` (or `kubectl auth can-i get secrets --as=system:serviceaccount:apps:kubernetes-mcp-server -A`) and confirm `no`.
