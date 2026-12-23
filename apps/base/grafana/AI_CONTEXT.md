# AI Context: Grafana

> **AI Maintenance Rule:** If you modify any files in this deployment, you MUST update both this `AI_CONTEXT.md` and the `README.md` to reflect your changes before completing your task.

## Purpose

Central dashboarding and visualization platform. Consumes metrics from Prometheus, logs from Loki, and application data from PostgreSQL.

## Architecture

- **Type:** Flux HelmRelease
- **Chart:** `grafana` v15.5.3 from `grafana-community`
- **Namespace:** `apps`
- **Node:** `quinn-hpprobook430g6`
- **Storage:** 25Gi PVC (`grafana`, `local-storage` class)
- **URL:** `http://grafana.k8s.local`

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `helm-release.yaml` | HelmRelease with all values (datasources, plugins, sidecar) |
| `ingress.yaml` | Ingress for `grafana.k8s.local` |
| `grafana-pvc.yaml` | 25Gi PersistentVolumeClaim |
| `dashboard-configmap.yaml` | ConfigMap with Kubernetes overview dashboard JSON |
| `dashboards/` | Additional dashboard JSON files |

## Key Configuration

- Sidecar enabled for dashboard auto-discovery (label `grafana_dashboard: "1"`)
- Four datasources configured inline in helm-release.yaml
- PVC is pre-created, not Helm-managed

## Dependencies

- **Depends on:** Prometheus (datasource), Loki (datasource), PostgreSQL (datasources: grafana_db, openwebui_db), Sources (HelmRepository), local-storage (PV)
- **Depended on by:** Nothing directly (end-user UI)

## Modification Notes

- Datasources are defined in `helm-release.yaml` under `datasources`
- To add a dashboard: create a ConfigMap with `grafana_dashboard: "1"` label, or add JSON to `dashboards/`
- Database credentials are embedded in Helm values — if DB passwords change, update here

2026-10-21 maintenance: the application image is pinned to `13.2.4`. Persistent state and the existing Helm chart/configuration are preserved; protected file and SQLite recovery copies are under `/var/backups/homelab-upgrade-20261021/` on the worker.
2026-12-20 maintenance: migrated `dashboards/mcp-tools.yaml` and `dashboards/mcp-security-audit.yaml` exclusively to IBM Context Forge (`context-forge`, `context-forge-web-ui`, and active Streamable HTTP MCP backends) after complete removal of MCPO.
2026-12-21 maintenance: rebuilt `dashboards/storage.yaml` (`uid: storage`) with `Node`/`Namespace` variables, fixed `sum()` PVC phase counts (resolving false Pending PVC counts), PromQL-aggregated PV/PVC/physical-disk tables (removing Helm/Flux scrape-label noise), whole-device disk throughput/IOPS, and Growth OS dedicated PVC usage.
2026-12-23 maintenance: moved from the deprecated `grafana.github.io` chart (10.5.15) to `grafana-community` 15.5.3. The image tag override is gone, so the chart version now sets the Grafana version (13.4.1). The container uses the distroless image with a read-only root filesystem: there is no shell to `kubectl exec` into. A database copy from before the move is in `/root/homelab-upgrade-20261223/` on the worker.
2026-12-23 maintenance: removed the MongoDB data source, `grafana-mongodb-datasource` plugin (including its folder on the PVC) and dashboard. The plugin needs an Enterprise license and MongoDB itself is disabled. Also removed the unused `PostgreSQL-Langfuse` and `ClickHouse-Langfuse` data sources left over from before Phoenix replaced Langfuse. To remove any other provisioned data source, also list it under `deleteDatasources` in `helm-release.yaml`; Grafana keeps it otherwise.
