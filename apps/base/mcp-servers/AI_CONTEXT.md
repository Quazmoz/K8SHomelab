# AI Context: MCP Servers

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Single-gateway Model Context Protocol (MCP) integration layer powered exclusively by **IBM Context Forge** (`mcp.k8s.local`). Provides all AI tools to OpenWebUI and other clients via native Streamable HTTP backends behind Context Forge Virtual Servers.

## Architecture

- **Type:** Multi-component (6 active Streamable HTTP MCP backends behind 1 central gateway)
- **Namespace:** `apps`
- **Gateway:** IBM Context Forge `v1.1.4` (`mcp.k8s.local`, port 4444) — sole MCP gateway with `AUTH_REQUIRED=true`, `MCP_REQUIRE_AUTH=true`, Authentik 2026.11.1 OIDC SSO (`SSO_GENERIC_*`, `SSO_API_TOKEN_AUTH_ENABLED=true`, `api_audience=context-forge`), group-to-team RBAC (`homelab-admins` / `mcp-operators` / `mcp-readonly`), per-user OAuth DB token storage + RFC 8693 delegation (`context-forge-gateway` Actor), per-user header passthrough (`X-Authenticated-User`, `X-Upstream-Authorization`), `hostAliases` for `auth.k8s.local` (`10.101.2.148`), and in-cluster SSRF allowlist (`10.96.0.0/12`, `10.244.0.0/16`)

### Sub-Deployments

| Component | Image | Node | Endpoint (Cluster-Internal) |
|---|---|---|---|
| **IBM Context Forge** | `ghcr.io/ibm/mcp-context-forge:v1.1.4` (digest-pinned) | `quinn-hpprobook430g6` | `http://context-forge.apps.svc.cluster.local:4444` (`/servers`, `/mcp`, `/sse`, `/health` on `mcp.k8s.local`) |
| **ContextForge Web UI** | `ghcr.io/ibm/contextforge-web-ui:0.5.0` (digest-pinned) | `orangepi6plus` | `http://mcp.k8s.local` (BFF on `:3000`, Redis DB `/1`, Authentik PKCE OIDC SSO via `/auth/sso/*`) |
| **Azure MCP Go** | `quazmoz/quazmoz:azure` | `quinn-hpprobook430g6` | `http://azure-mcp-go.apps.svc.cluster.local:8080/mcp` |
| **ClickUp MCP** | `quazmoz/quazmoz:clickup` | `quinn-hpprobook430g6` | `http://clickup-mcp-server.apps.svc.cluster.local:5000/mcp` |
| **GroupMe Backend** | `quazmoz/quazmoz:groupme` | `quinn-hpprobook430g6` | `http://groupme-backend.apps.svc.cluster.local:5000/mcp` |
| **Kubernetes MCP** | `quay.io/containers/kubernetes_mcp_server:v0.2.0` (digest-pinned) | `orangepi6plus` | `http://kubernetes-mcp-server.apps.svc.cluster.local:8080/mcp` (read-only) |
| **Postgres MCP** | `docker.io/bytebase/dbhub:2.4.0` (digest-pinned) | `orangepi6plus` | `http://postgres-mcp.apps.svc.cluster.local:8000/mcp` (read-only multi-DB) |
| **n8n MCP** | *(built-in to n8n)* | `quinn-hpprobook430g6` | `http://n8n.apps.svc.cluster.local:5678/mcp-server/http` (bearer token) |

## Directory Structure

```
mcp-servers/
├── kustomization.yaml
├── README.md
├── AI_CONTEXT.md
├── contextforge/     # IBM Context Forge + all native Streamable HTTP MCP backends
├── ansible-mcp/      # Disabled Ansible MCP server
├── legacy/           # Disabled/reference resources
└── standalone/       # Standalone reference configs
```

## Key Details

- `kubernetes-mcp-server` runs with `read_only = true` and a dedicated least-privilege `kubernetes-mcp-cluster-reader` ClusterRole (pods, workloads, networking, storage, metrics, and Flux CRDs — `get/list/watch` only).
- `postgres-mcp` (Bytebase DBHub) serves read-only SQL and schema search across all 6 active PostgreSQL databases (`postgres`, `openwebui_db`, `context_forge`, `grafana_db`, `groupme_tokens`, `azure_mcp_go`) via `${PG_PASSWORD}` interpolation from `postgres-credentials`.
- `context-forge` keeps `SSRF_PROTECTION_ENABLED=true` while allowing only cluster Service/Pod CIDRs (`SSRF_ALLOWED_NETWORKS=["10.96.0.0/12", "10.244.0.0/16"]`).
- GroupMe uses `NetworkPolicy` to deny direct external ingress and receives per-user tokens from OpenWebUI via Context Forge `X-Upstream-Authorization` passthrough.
- Multiple secrets required: `context-forge-secrets`, `context-forge-auth`, `context-forge-oidc` (SOPS-encrypted Authentik OIDC + RFC 8693 delegation credentials), `postgres-credentials`, `azure-mcp-credentials`, `clickup-mcp-credentials`, `groupme-mcp-secret`, `n8n-mcp-credentials`.

## Dependencies

- **Depends on:** PostgreSQL (`context_forge`, `groupme_tokens`, `azure_mcp_go`, etc.), Redis (Context Forge cache), n8n (native MCP endpoint), local-storage
- **Depended on by:** OpenWebUI (all MCP connections routed through Context Forge Virtual Servers), Homepage (monitoring), Prometheus (`MCPGateway*` alerts)

## Maintenance Notes

- 2026-10-21: ContextForge pinned with `Recreate` strategy to stop old writers before migrations.
- 2026-12-18: Upgraded ContextForge to `v1.1.3` (digest-pinned); deployed native Streamable HTTP `kubernetes-mcp-server` (`v0.2.0`) and `postgres-mcp` (`bytebase/dbhub:2.3.0`) on `orangepi6plus`; registered all 6 active backends (Azure, ClickUp, GroupMe, Kubernetes, Postgres, n8n) and Virtual Servers in Context Forge; migrated OpenWebUI `tool_server.connections` exclusively to Context Forge.
- 2026-12-20: Removed the retired `mcpo/` manifest directory and remaining legacy proxy files after verifying full live migration to IBM Context Forge.
- 2026-12-21: Enabled `AUTH_REQUIRED=true`, `MCP_REQUIRE_AUTH=true`, Authentik 2026.8.3 OIDC (`context-forge-oidc.secret.enc.yaml`), group-to-team RBAC (`homelab-admins`, `mcp-operators`, `mcp-readonly`), team-scoped Virtual Servers (`Kubernetes`, `Postgres`, `n8n`, `Azure` -> `homelab-admins`; `ClickUp` -> `mcp-operators`), per-user OAuth DB token storage, and live-verified RFC 8693 (`actor_token`) delegation + two-user Confused Deputy RBAC enforcement (ADR-0006).
- 2026-12-23: Upgraded ContextForge to `v1.1.4`, Web UI to `0.5.0` (image moved to `ghcr.io/ibm/contextforge-web-ui`) and `dbhub` to `2.4.0`. v1.1.4 makes gateways with an unset `passthrough_headers` inherit the global allowlist, so the Azure, ClickUp, Kubernetes, n8n and Postgres gateways are explicitly set to `[]`; set the same on any new gateway that must not receive `X-Authenticated-User`.
