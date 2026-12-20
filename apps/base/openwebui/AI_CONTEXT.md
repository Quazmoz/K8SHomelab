# AI Context: OpenWebUI

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Primary AI chat interface. Connects to local LLM backends, supports RAG via vector search, exports telemetry traces, and integrates MCP tools for extended capabilities.

## Architecture

- **Type:** Deployment
- **Image:** `ghcr.io/open-webui/open-webui:v0.8.8`
- **Namespace:** `apps`
- **Port:** 8080
- **Node:** x86 only (`nodeAffinity: NotIn arm, arm64`)
- **Storage:** 5Gi PVC (`openwebui-pvc`, `local-storage`)
- **URL:** `http://openwebui.k8s.local`

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `openwebui-deployment.yaml` | Deployment with extensive env vars (DB, RAG, OTEL, auth) |
| `openwebui-ingress.yaml` | Ingress with 3600s proxy timeouts for long-running LLM streams |
| `openwebui-pvc.yaml` | 5Gi PVC |
| `tools/` | MCP tool Python scripts |

## Key Configuration

- `DATABASE_URL` → PostgreSQL (`openwebui_db`) via `postgres-credentials` secret
- `OPENAI_API_BASE_URL` → `http://bifrost.apps.svc.cluster.local:8080/v1` (Bifrost OSS LLM Inference Plane, ADR-0004; `OPENAI_API_KEY` optionally injected from `bifrost-consumer-keys` / `VK_OPENWEBUI`)
- `ENABLE_FORWARD_USER_INFO_HEADERS=true` → forwards `X-OpenWebUI-User-*` and `X-OpenWebUI-Chat-Id` headers to Bifrost for user attribution in logs/Phoenix traces
- Note: Because OpenWebUI persists provider connections in `openwebui_db`, also update **Admin Panel → Settings → Connections** to `http://bifrost.apps.svc.cluster.local:8080/v1` with `vk-openwebui`
- RAG: Qdrant engine, `text-embedding-3-small`, chunk 1000, overlap 100, top_k 5
- OTEL: traces to `phoenix.apps.svc.cluster.local:4317` via gRPC
- Auth: `WEBUI_AUTH=true`, signup enabled
- Audit: `AUDIT_LOG_LEVEL=REQUEST_RESPONSE`

## Dependencies

- **Depends on:** PostgreSQL (user data, chat history), Qdrant (RAG vector store), Bifrost OSS (`http://bifrost.apps.svc.cluster.local:8080/v1`, LLM backend), Phoenix (trace export), IBM ContextForge (MCP tools)
- **Depended on by:** Nothing directly (end-user UI)

## Modification Notes

- Environment variables control all integrations — check deployment spec carefully
- Ingress timeout of 3600s is critical for LLM streaming responses
- Ingress adds `Cache-Control: no-cache` to everything except `/_app/immutable/`; without it browsers keep the old app shell after an upgrade and reload-loop on 404ing chunks
- The `tools/` directory contains MCP tool definitions loaded by OpenWebUI
- Password for DB comes from `postgres-credentials` secret
- Resource limits are high (8Gi RAM, 4 CPU) to handle LLM proxy workloads

2026-10-21 maintenance: application image `ghcr.io/open-webui/open-webui:v0.12.3` is pinned explicitly; existing storage and configuration are preserved. Recreate stops the old process before startup migrations, preserving the PVC and avoiding concurrent versions writing the same database. The active PostgreSQL database had 2 users and 435 chats before migration; its full SQL recovery point was restore-tested. Protected supplemental SQLite/file recovery points are under `/var/backups/homelab-upgrade-20261021/` on the worker.
