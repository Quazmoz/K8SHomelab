---
title: IBM Context Forge single-gateway MCP and 2026-12-18 upgrade findings
author: Quinn
date: 2026-12-18
branch: main
id: l-22050f1c
scope: repo
status: active
src: agent
touches:
  - apps/base/mcp-servers/contextforge/context-forge.yaml
  - apps/base/mcp-servers/kustomization.yaml
  - apps/base/sysbox/sysbox-install.yaml
  - apps/base/mcp-servers/contextforge/kubernetes-mcp-server.yaml
  - apps/base/mcp-servers/contextforge/postgres-mcp.yaml
---

## Decided
- Consolidated all homelab MCP integrations behind IBM Context Forge v1.1.3 (`apps/base/mcp-servers/contextforge/context-forge.yaml`) and retired MCPO from `apps/base/mcp-servers/kustomization.yaml`.
- Kept Context Forge SSRF protection enabled (`SSRF_PROTECTION_ENABLED=true`) with a narrow in-cluster allowlist `SSRF_ALLOWED_NETWORKS=["10.96.0.0/12", "10.244.0.0/16"]` so `*.apps.svc.cluster.local` MCP backends remain reachable without exposing LAN or link-local metadata addresses.
- Added `X-Upstream-Authorization` to `DEFAULT_PASSTHROUGH_HEADERS` so Context Forge v1.1.3 forwards GroupMe per-user tokens cleanly as upstream `Authorization`.
- Deployed native Streamable HTTP read-only `kubernetes-mcp-server` (`quay.io/containers/kubernetes_mcp_server:v0.2.0`) and multi-DB read-only `postgres-mcp` (`docker.io/bytebase/dbhub:2.3.0`) on `orangepi6plus`, and wired n8n natively via `/mcp-server/http` using its `mcp-server-api` audience key.
- Added `sysbox-runtime NotIn ["running"]` nodeAffinity on `apps/base/sysbox/sysbox-install.yaml` so `sysbox-deploy-k8s` (whose installer script rejects Kubernetes v1.37) stops CrashLoopBackOff on nodes where host Sysbox is already running while preserving `RuntimeClass/sysbox-runc`.

## Tried and ruled out
- `crystaldba/postgres-mcp:latest` (published SSE image) crashes its SSE stream with Pydantic validation errors when Context Forge v1.1.3 sends optional `server/discover`; replaced with `bytebase/dbhub:2.3.0` (`--transport http --allowed-hosts postgres-mcp,...` + TOML `readonly = true` across all 6 active DBs).
- `n8n-mcp-credentials` previously held a `public-api` audience key which returned HTTP 401 on `/mcp-server/http`; n8n native MCP requires the `mcp-server-api` audience key.
- Leaving stale pre-v1.0.x encrypted `auth_value` on disabled gateway rows in `context_forge.gateways` causes `GET /gateways` to fail with HTTP 500 `cryptography.exceptions.InvalidTag`.

## Watch out
- `orangepi6plus` has no RTC battery: after a reboot, static control-plane containers created before NTP sync get older `CreatedAt` timestamps than previous Exited containers, causing kubelet to loop on `CreateContainerError` name-reservation collisions while the real control-plane containers keep running. Removing the stale Exited containers and NotReady sandboxes via `crictl rm`/`rmp` restores `1/1 Running` with zero control-plane restarts.
- `openwebui_db` contains a `mercor` schema of mirror views (`mercor.*` -> `public.*`); upstream OpenWebUI Alembic migrations that `DROP TABLE` (such as `pinned_note` in v0.14.x) fail with `DependentObjectsStillExist` until the matching obsolete `mercor.<table_name>` view is dropped.
- In the code: `apps/base/mcp-servers/kustomization.yaml`, `apps/base/mcp-servers/contextforge/context-forge.yaml`, `apps/base/mcp-servers/contextforge/kubernetes-mcp-server.yaml`, `apps/base/mcp-servers/contextforge/postgres-mcp.yaml`, `apps/base/sysbox/sysbox-install.yaml`. Pre-upgrade backups were saved at `/backup/postgres_backup_20261218_205528.sql.gz` (Pi) and `/var/backups/homelab-upgrades-20261218/n8n-pre-v3-20261218.tar.gz` (HP).
