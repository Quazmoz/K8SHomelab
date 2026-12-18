# MCP Servers

Model Context Protocol (MCP) tools for OpenWebUI and homelab agents, consolidated exclusively behind **IBM Context Forge** (`v1.1.3`).

> **MCPO Retired (2026-12-18):** All MCP traffic now routes exclusively through IBM Context Forge using native Streamable HTTP backends. MCPO (`mcpo.k8s.local`) has been removed from GitOps, freeing ~1 GiB RAM on `orangepi6plus` and eliminating unauthenticated LAN ingress exposure.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                             OpenWebUI                                   │
│           (All MCP tools connected exclusively via Context Forge)       │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ Streamable HTTP (/servers/<id>/mcp)
┌──────────────────────────────────▼──────────────────────────────────────┐
│                     IBM Context Forge (v1.1.3)                          │
│              http://context-forge.apps.svc.cluster.local:4444           │
│                       Admin UI: http://mcp.k8s.local                    │
└───┬──────────┬──────────┬──────────┬──────────────┬──────────────┬──────┘
    │          │          │          │              │              │
┌───▼───┐  ┌───▼───┐  ┌───▼───┐  ┌───▼──────┐  ┌───▼──────┐  ┌───▼───┐
│ Azure │  │ClickUp│  │GroupMe│  │Kubernetes│  │ Postgres │  │  n8n  │
│  Go   │  │  MCP  │  │Backend│  │MCP v0.2.0│  │DBHub 2.3 │  │Native │
│:8080  │  │ :5000 │  │ :5000 │  │  :8080   │  │  :8000   │  │ :5678 │
│ /mcp  │  │ /mcp  │  │ /mcp  │  │  /mcp    │  │  /mcp    │  │/mcp.. │
└───────┘  └───────┘  └───────┘  └──────────┘  └──────────┘  └───────┘
```

## Active Gateways & Virtual Servers

| Domain | Backend URL (Cluster-Internal) | Mode / Auth | Context Forge Virtual Server |
|---|---|---|---|
| **Kubernetes** | `http://kubernetes-mcp-server.apps.svc.cluster.local:8080/mcp` | Read-only RBAC (`v0.2.0`) | `/servers/615c1abfec6a4a588872c4d8f336a22d/mcp` |
| **PostgreSQL** | `http://postgres-mcp.apps.svc.cluster.local:8000/mcp` | Read-only multi-DB (`dbhub:2.3.0`) | `/servers/8643457a298449f88a6a18188efead28/mcp` |
| **n8n** | `http://n8n.apps.svc.cluster.local:5678/mcp-server/http` | Bearer (`mcp-server-api` key) | `/servers/8d6d3d1e0b674bc8a3dcb8d7fdb4f0ac/mcp` |
| **Azure** | `http://azure-mcp-go.apps.svc.cluster.local:8080/mcp` | Internal | `/servers/b971117199c24f7884f5a370b17f7c1e/mcp` |
| **ClickUp** | `http://clickup-mcp-server.apps.svc.cluster.local:5000/mcp` | Shared API key in backend | `/servers/7ea8227ae58043358efb11b23c9a68b9/mcp` |
| **GroupMe** | `http://groupme-backend.apps.svc.cluster.local:5000/mcp` | `X-Upstream-Authorization` passthrough | `/servers/3fe5c4a5df1c48198005422a911686c1/mcp` |

## Directory Structure

```
mcp-servers/
├── kustomization.yaml                      # Flux Kustomize resources (Context Forge stack only)
├── README.md                               # This file
├── AI_CONTEXT.md                           # AI agent maintenance context
├── contextforge/
│   ├── context-forge.yaml                  # IBM Context Forge v1.1.3 API gateway, service, ingress
│   ├── context-forge-web-ui.yaml           # ContextForge Web UI v0.4.0 BFF+SPA (orangepi6plus; replaces deprecated Admin UI)
│   ├── context-forge-servers.yaml          # Documented gateway & virtual server inventory
│   ├── context-forge-rbac.yaml             # Context Forge RBAC
│   ├── kubernetes-mcp-server.yaml          # Native Streamable HTTP read-only K8s MCP (orangepi6plus)
│   ├── postgres-mcp.yaml                   # Bytebase DBHub read-only multi-DB Postgres MCP (orangepi6plus)
│   ├── azure-mcp-go-deployment.yaml        # Azure Go MCP backend
│   ├── clickup-mcp-server.yaml             # ClickUp MCP backend
│   ├── groupme-backend.yaml                # GroupMe MCP backend
│   └── groupme-netpol.yaml                 # GroupMe ingress NetworkPolicy
├── ansible-mcp/                            # Disabled Ansible MCP server
├── mcpo/                                   # Retired historical configs (unreferenced by Flux)
└── legacy/                                 # Deprecated/reference resources
```

## Security & Operations

- **Single Entry Point:** Only IBM Context Forge (`http://mcp.k8s.local`) is exposed internally for MCP administration; backend MCP servers remain ClusterIP-only (GroupMe additionally denies direct ingress via NetworkPolicy).
- **SSRF Protection:** Context Forge keeps `SSRF_PROTECTION_ENABLED=true` with `SSRF_ALLOWED_NETWORKS=["10.96.0.0/12", "10.244.0.0/16"]` so only Kubernetes Service/Pod CIDRs are reachable.
- **Read-Only Infrastructure MCP:** Both `kubernetes-mcp-server` (`read_only = true` + read-only ClusterRole) and `postgres-mcp` (`readonly = true`, `max_rows = 500` across `postgres`, `openwebui_db`, `context_forge`, `grafana_db`, `groupme_tokens`, `azure_mcp_go`) prevent accidental mutations.
- **Database Migrations:** Context Forge uses `strategy: Recreate` so only one replica writes during schema migrations. Always back up PostgreSQL before upgrading.
