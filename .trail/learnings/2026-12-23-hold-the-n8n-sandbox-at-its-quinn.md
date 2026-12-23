---
title: "Hold the n8n sandbox at its last chart with a persistent Docker root, and block new header inheritance before the Context Forge upgrade"
author: Quinn
date: 2026-12-23
branch: main
cost: { minutes: 36, tokens: 351266 }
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

## Tried and ruled out
- Going straight to sandbox chart 0.19.10 / service 1.19.0: charts 0.9.5 and later fail to render when Sysbox is combined with `runner.dockerDataRoot.persistence.enabled`. Moving past 0.9.0 means switching the runner to a bounded `emptyDir` and recreating its StatefulSet.
- Dropping the Authentik nonce patch with 2026.11.1: reading that release's `IDToken.to_access_token()` shows it still leaves `nonce` in access tokens, so the patch stays.
- Rolling out first and relying on the readiness check: with the Recreate strategy the old gateway had already stopped, so MCP was down for about nine minutes while the new pod crash-looped on `cannot alter type of a column used by a view or rule`.

## Watch out
- Authentik 2026.11 refuses to start without a Base URL. It was already set in the live system settings; check it again before restoring an older database.
- The Context Forge Web UI image moved from `ghcr.io/contextforge-org/contextforge-web-ui` to `ghcr.io/ibm/contextforge-web-ui`; the old path has no 0.5.0 tag.
- A new Context Forge gateway left with an unset list will inherit the global headers. Set it to `[]` unless it needs them.
- `trail check` flags these files on word matches alone; read each hit before treating it as a real conflict.
- `context_forge` has 51 `mercor` views and `openwebui_db` has 38. Before upgrading either app, compare the new migrations with the columns those views use.
- The migration is transactional, so a failed attempt left the old schema and data intact.
