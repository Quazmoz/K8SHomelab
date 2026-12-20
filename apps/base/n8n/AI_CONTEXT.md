# AI Context: n8n Workflow Automation

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Visual workflow automation platform for integrations, MCP-connected automations, RAG pipelines, and bot workflows.

## Architecture

- **Type:** Deployment
- **Image:** `n8nio/n8n:2.35.7`
- **Namespace:** `apps`
- **Port:** 5678
- **Node:** `quinn-hpprobook430g6`
- **Storage:** 15Gi PVC (`n8n-data-pvc`, `local-storage`)
- **URL:** `http://n8n.k8s.local`

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `n8n-deployment.yaml` | Deployment (image, env, health checks, volumes) |
| `n8n-service.yaml` | ClusterIP service |
| `n8n-ingress.yaml` | Ingress with 50m body size |
| `n8n-pv.yaml` | PersistentVolume |
| `n8n-pvc.yaml` | PersistentVolumeClaim |
| `n8n.env` | Environment source for the hash-named `n8n-config` ConfigMap |
| `n8n-groupme-workflows.yaml` | GroupMe workflow ConfigMap |
| `n8n-langchain-rag-workflow.yaml` | RAG workflow ConfigMap |
| `n8n-interview-agent-workflows.yaml` | Interview agent workflow ConfigMap |
| `workflows/` | Additional workflow JSON files |

## Key Configuration

- MCP integration enabled via `N8N_MCP_ENABLED=true`
- Instance AI sandbox configured through the internal n8n Sandbox Service
- Instance AI web research configured through `N8N_INSTANCE_AI_SEARXNG_URL=http://searxng.apps.svc.cluster.local:8080`
- Bifrost LLM Inference Plane (`ADR-0004`): `BIFROST_BASE_URL=http://bifrost.apps.svc.cluster.local:8080/v1` + optional `BIFROST_API_KEY` from `bifrost-consumer-keys` (`VK_N8N`). Existing OpenAI credentials stored in n8n's SQLite DB should be pointed at `http://bifrost.apps.svc.cluster.local:8080/v1` using `vk-n8n` in the n8n UI.
- Optional `GROUPME_TOKEN` from secret `groupme-mcp-credentials`
- Health checks: HTTP `/healthz` on port 5678
- Database: uses n8n's built-in SQLite by default (stored on PVC)
- Ingress allows 50m request body for file uploads

## Dependencies

- **Depends on:** PostgreSQL (if DB configured externally), local-storage (PV), Bifrost OSS (`http://bifrost.apps.svc.cluster.local:8080/v1`, LLM inference)
- **Depended on by:** IBM Context Forge (native n8n Streamable HTTP MCP endpoint), Homepage (monitoring), **OpenClaw (n8n skill)**

## OpenClaw Integration

OpenClaw has an `n8n` skill that calls the n8n REST API (`/api/v1`).
- The API is enabled via `N8N_PUBLIC_API_DISABLED=false` in the ConfigMap.
- An API key must be generated in n8n **Settings → API → Create an API key** and stored as `N8N_API_KEY` in the `openclaw-credentials` Kubernetes Secret.
- OpenClaw connects at `http://n8n.apps.svc.cluster.local:5678` (internal service).
- Skill definition: `apps/base/openclaw/n8n-skill-configmap.yaml`.

## Modification Notes

- Workflow ConfigMaps are separate from the main deployment
- Non-secret environment variables come from `n8n.env`; Kustomize adds a
  content hash to the generated ConfigMap name so changes roll the Deployment
- Secret environment variables remain in the deployment spec
- The PV is defined separately (`n8n-pv.yaml`) from the main `local-storage/storage.yaml`
- GroupMe token is optional — deployment works without it

2026-10-21 maintenance: application image `n8nio/n8n:2.44.5` is pinned explicitly; existing storage and configuration are preserved. Recreate stops the old process before startup migrations, preserving the PVC and avoiding concurrent versions writing the same database. Protected SQLite/file recovery points are under `/var/backups/homelab-upgrade-20261021/` on the worker.
