# OpenWebUI

## Overview

OpenWebUI is the primary AI chat interface for the homelab. It connects to LLM backends (Ollama/LlamaCpp), supports RAG via Qdrant, exports traces to Phoenix for observability, and integrates MCP tools.

## Access

- **URL:** [http://openwebui.k8s.local](http://openwebui.k8s.local)
- **Auth:** Built-in authentication (signup enabled)

## Configuration

| Setting | Value |
|---------|-------|
| **Image** | `ghcr.io/open-webui/open-webui:v0.8.8` |
| **Port** | 8080 |
| **Storage** | 5Gi PVC (`local-storage`) |
| **Node** | x86 only (NotIn arm/arm64) |
| **Resources** | Requests: 1Gi/500m, Limits: 8Gi/4000m |
| **Database** | PostgreSQL (`openwebui_db`) |

## Integrations

| Integration | Target |
|-------------|--------|
| LLM Backend | `http://bifrost.apps.svc.cluster.local:8080/v1` (Bifrost OSS via `VK_OPENWEBUI`, user-info headers forwarded) |
| Vector DB (RAG) | Qdrant (`qdrant.apps.svc.cluster.local:6333`) |
| Traces (OTEL) | Phoenix (`phoenix.apps.svc.cluster.local:4317` gRPC) |
| MCP Tools | Exclusively via IBM Context Forge Virtual Servers |

## RAG Configuration

- **Engine:** Qdrant
- **Embedding Model:** `text-embedding-3-small`
- **Chunk Size:** 1000, Overlap: 100

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `openwebui-deployment.yaml` | Deployment with all env vars |
| `openwebui-ingress.yaml` | Ingress (3600s proxy timeouts for streaming) |
| `openwebui-pvc.yaml` | 5Gi PVC |
| `tools/` | MCP tool definitions |

## Troubleshooting

```bash
# Check pod
kubectl get pods -n apps -l app=openwebui

# View logs
kubectl logs -n apps -l app=openwebui --tail=100

# Check database connectivity
kubectl exec -it -n apps deploy/openwebui -- python -c "import psycopg2; print('OK')"
```

2026-10-21 maintenance: application image `ghcr.io/open-webui/open-webui:v0.12.3` is pinned explicitly; existing storage and configuration are preserved. Recreate stops the old process before startup migrations, preserving the PVC and avoiding concurrent versions writing the same database. The active PostgreSQL database had 2 users and 435 chats before migration; its full SQL recovery point was restore-tested. Protected supplemental SQLite/file recovery points are under `/var/backups/homelab-upgrade-20261021/` on the worker.
