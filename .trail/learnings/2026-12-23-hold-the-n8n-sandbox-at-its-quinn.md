---
title: "Hold the n8n sandbox at its last chart with a persistent Docker root, and block new header inheritance before the Context Forge upgrade"
author: Quinn
date: 2026-12-23
branch: main
cost: { minutes: 101, tokens: 756872 }
id: l-8da792c1
scope: repo
status: active
src: agent
touches:
  - apps/base/n8n/n8n-deployment.yaml
  - apps/base/sources/n8n-sandbox-oci.yaml
  - apps/base/n8n-sandbox/helm-release.yaml
  - apps/base/mcp-servers/contextforge/context-forge.yaml
  - ".github/copilot-instructions.md"
  - ".github/skills/mcp-integration/SKILL.md"
  - AGENT_CONTEXT.md
  - apps/base/mcp-servers/AI_CONTEXT.md
  - apps/base/mcp-servers/README.md
  - apps/base/mcp-servers/contextforge/postgres-mcp.yaml
---

## Decided
- Upgrade the n8n sandbox only as far as chart 0.9.0 / service 1.6.0. It is the newest chart that still renders Sysbox isolation with a persistent Docker root. Rendering 0.7.1 against 0.9.0 showed only image, label and environment changes, with no change to immutable StatefulSet fields.
- Before moving Context Forge from 1.1.3 to 1.1.4, set an explicit empty passthrough list on every gateway whose list was unset (Azure, ClickUp, Kubernetes, n8n, Postgres). On 1.1.3 unset and empty behave the same; from 1.1.4 an unset list inherits the global allowlist, so those backends would start receiving the caller's identity header.
- Follow n8n's `stable` Docker tag rather than the highest version number: on 2026-12-23 stable was 3.7.4 while 3.8.0 was still a pre-release.
- In the code: `apps/base/sources/n8n-sandbox-oci.yaml`, `apps/base/n8n-sandbox/helm-release.yaml`, `apps/base/mcp-servers/contextforge/context-forge.yaml`, `apps/base/n8n/n8n-deployment.yaml`; the gateway setting is live data in `context_forge.gateways.passthrough_headers`, not in Git.
- When a mirror view blocks a column change, apply the migration's own change, drop the affected views and recreate them from a saved dump in one transaction, then restart the app. The Context Forge 1.1.4 migration skips columns that are already the new size, so it then ran cleanly and the views came back identical.
- In the code: database `context_forge`, views `mercor.tools` and `mercor.a2a_agents`, columns `tools.url` and `a2a_agents.endpoint_url` widened to `varchar(2048)`, migration `c3d4e5f6a7b8`.
For the 1.37.3 to 1.37.4 patch the HP worker was cordoned, not drained. It is the only schedulable worker, so a drain takes every app offline. A patch-level kubelet restart leaves running containers alone: pod UIDs and restart counts were identical before and after, and an ingress probe every second saw no failures. Keep the drain for minor-version hops, where Kubernetes requires it.

Order used: Flux, then Calico, then the control plane, then the worker, with every image cached on the nodes first.
Grafana moved to the grafana-community chart and the image tag override was removed. The override existed only because the old chart was frozen; the new one tracks Grafana releases, so one version bump covers both. The old grafana Helm repository stays because Alloy still comes from it.
Verify Grafana dashboards by reading the `resource` table (rows where resource = 'dashboards') in grafana.db. Data sources and users are still read from `data_source` and `user`.
- The n8n sandbox moved past the earlier hold at chart 0.9.0 to chart 0.19.11 / service 1.20.0. The runner's Docker root is now a 16 GiB emptyDir, the only kind the chart supports with Sysbox. The old volume held only image layers, so nothing was migrated.
- The image tag overrides were removed. All images are only supported together, and the pinned chart sets them, so one digest change upgrades everything.
- 1.20.0 was chosen over 1.19.0 because its preinstalled workflow SDK is closest to the one n8n 3.7.4 pins. n8n gives its first npm install 120 seconds: it took 98 seconds on 1.6.0 and 54 on 1.20.0.
- Before switching, a complete copy ran in its own namespace with its own certificates and a copy of the API database, and passed the same end-to-end test through n8n's bundled client.

In the code: `apps/base/n8n-sandbox/helm-release.yaml`, `apps/base/sources/n8n-sandbox-oci.yaml`, `apps/base/n8n-sandbox/README.md`.

## Tried and ruled out
- Going straight to sandbox chart 0.19.10 / service 1.19.0: charts 0.9.5 and later fail to render when Sysbox is combined with `runner.dockerDataRoot.persistence.enabled`. Moving past 0.9.0 means switching the runner to a bounded `emptyDir` and recreating its StatefulSet.
- Dropping the Authentik nonce patch with 2026.11.1: reading that release's `IDToken.to_access_token()` shows it still leaves `nonce` in access tokens, so the patch stays.
- Rolling out first and relying on the readiness check: with the Recreate strategy the old gateway had already stopped, so MCP was down for about nine minutes while the new pod crash-looped on `cannot alter type of a column used by a view or rule`.
Following the December minor-hop drain procedure for a patch release. It adds an outage and puts the Redis and Alertmanager emptyDir data at risk for no benefit.
Treating the dashboard sidecar's 'Invalid username or password' reload error as a regression from the chart move. Loki shows the same 401 on 2026-12-20 and 2026-12-21 under the old chart. The admin login stored in the chart's secret no longer matches the one in Grafana.
Counting rows in the legacy `dashboard` table. Grafana stopped updating it on 2026-08-24, so it still lists deleted dashboards and hides real changes.
- Avoiding 1.19.x and later because of upstream issue 474 (inner Docker fails under Sysbox with "mkdir /var/run/docker: permission denied"). It did not occur with 1.20.0 on this node (Sysbox 0.7.1, kernel 7.0).

## Watch out
- Authentik 2026.11 refuses to start without a Base URL. It was already set in the live system settings; check it again before restoring an older database.
- The Context Forge Web UI image moved from `ghcr.io/contextforge-org/contextforge-web-ui` to `ghcr.io/ibm/contextforge-web-ui`; the old path has no 0.5.0 tag.
- A new Context Forge gateway left with an unset list will inherit the global headers. Set it to `[]` unless it needs them.
- `trail check` flags these files on word matches alone; read each hit before treating it as a real conflict.
- `context_forge` has 51 `mercor` views and `openwebui_db` has 38. Before upgrading either app, compare the new migrations with the columns those views use.
- The migration is transactional, so a failed attempt left the old schema and data intact.
- kubeadm upgrade apply renews all leaf certificates by default and restarts etcd even when the etcd version is unchanged. Take the etcd snapshot first regardless.
- The Calico operator crash-loops for a minute or two while the API server restarts and recovers by itself. Check its restart count is stable before treating it as a fault.
- groupme.k8s.local times out by design: its network policy admits only Context Forge, Open WebUI and n8n, not the ingress.

In the code: recovery files are in /var/backups/homelab-kubernetes-20261223 on each node (etcd snapshot, /etc/kubernetes, Calico v3.33.0 specs). FelixConfiguration/default iptablesMarkMask survived the Calico manifests unchanged.
Dashboards still load, because the file provider rereads them every 30 seconds. The Grafana container is distroless, so kubectl exec has no shell; read the database from the worker's /mnt/k8s-data/grafana instead.

In the code: `apps/base/grafana/helm-release.yaml` and `apps/base/sources/helm-repositories.yaml`.
Grafana keeps a provisioned data source after it leaves the config. List it under deleteDatasources too. A plugin removed from the config also stays on the PVC and keeps loading until its folder is deleted.

In the code: `apps/base/grafana/helm-release.yaml`.
- volumeClaimTemplates is immutable: delete the runner StatefulSet right before pushing a storage change, or the Helm upgrade fails and rolls back. Downtime was about three and a half minutes.
- Every new runner pod downloads the sandbox image again (about 380 MB, 3 minutes on a good day, much longer when the uplink is slow) and is unready until then. A container restart in the same pod keeps it.
- Read the chart digest from the registry, not from parallel `helm pull` output, which interleaves.
- n8n pins a newer SDK with each release. If sandbox setup starts timing out after an n8n upgrade, upgrade the sandbox too.

In the code: `apps/base/n8n-sandbox/helm-release.yaml`, `apps/base/sources/n8n-sandbox-oci.yaml`.
