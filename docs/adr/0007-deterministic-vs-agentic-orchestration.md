# ADR-0007: Deterministic vs. Agentic Orchestration Boundary (n8n vs. Paperclip)

- **Status:** `Proposed`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/n8n/n8n-deployment.yaml`, `apps/base/paperclip/paperclip.yaml`, `apps/base/paperclip/README.md`, `apps/base/changedetection/`, `apps/base/searxng/`, `docs/GROWTH_OS_INFRASTRUCTURE.md`

---

## Context & Problem Statement

This homelab runs two overlapping orchestration platforms:
- **n8n** (`n8nio/n8n:3.6.8` on `quinn-hpprobook430g6`, 15Gi SQLite PVC, `N8N_MCP_ENABLED=true`, wired to `searxng`, `changedetection.io`, and `n8n-sandbox`).
- **Paperclip** (`paperclip:2026.1214.0` on `orangepi6plus`, 20Gi PVC with embedded Postgres, hosting 3 companies / 34 agents, budgets, and approval boards).

Without a hard architectural boundary between them, two costly anti-patterns recur:
1. **Agentic sprawl into deterministic glue:** Running polling loops, web scraping, webhook retries, or JSON transforms inside Paperclip agents burns LLM tokens, introduces non-deterministic parsing bugs, and triggers OOMKills on `orangepi6plus` (each concurrent Paperclip OpenCode run consumes ~0.5–1 GiB RAM; `paperclip.yaml` already had to bump limits from 4Gi to 8Gi after ~5 concurrent runs OOMKilled).
2. **Governance sprawl into n8n:** Building multi-agent planning, cost budgets, or human-in-the-loop (HITL) business approvals inside ad-hoc n8n workflows loses centralized org auditability, budget ceilings, and board approval records.
3. **Full-auto permission hazard:** Since Paperclip `v2026.1001.0`, agents without an explicit permission mode default to **full auto** (`allow` / `approve-all`), making unguarded external side effects dangerous unless execution boundaries are strictly enforced.

## Decision Drivers

- **Security & Governance:** External side effects (PR merges, customer outreach, production writes, paid spend) must pass deterministic approval gates outside the LLM's own judgment.
- **Blast Radius:** Bound runaway LLM spend and prevent high-frequency webhook bursts from waking expensive agent runtimes.
- **GitOps Compatibility:** Keep n8n workflow definitions exportable/versioned in `apps/base/n8n/workflows/` and Paperclip configuration/operators reproducible via `scripts/paperclip/`.
- **Homelab RAM/CPU Limits:** Keep high-frequency lightweight I/O on `quinn-hpprobook430g6` (`n8n`, `256Mi`–`2Gi`) and reserve `orangepi6plus` Paperclip concurrency (`1` per agent) strictly for judgment-requiring tasks.
- **Cost:** Reserve frontier/cloud model tokens exclusively for reasoning—never for deterministic ETL or deduplication.

## Considered Options

- **Option 1: Strict Two-Layer Split — n8n for Deterministic Execution, Paperclip for Agentic Control Plane (Chosen)**
  - *Pros:* Matches each tool to its strength; slashes token waste and `orangepi6plus` RAM spikes; keeps webhooks/retries/idempotency deterministic and fast; preserves Paperclip as the single system of record for goals, agent budgets, and HITL approvals.
  - *Cons:* Requires maintaining clean signed webhook / MCP contracts between the two systems and resisting the temptation to duplicate logic across both UIs.
- **Option 2: Paperclip-Only (Agents Handle Webhooks, Scraping, and Glue)**
  - *Pros:* One orchestration UI.
  - *Cons:* High token cost, fragile retries, severe RAM pressure on `orangepi6plus`, and mixes untrusted raw HTML/crawl payloads directly into agent prompts (high indirect prompt-injection risk).
- **Option 3: n8n-Only (Build Agent Loops & Approvals Inside n8n)**
  - *Pros:* Saves `orangepi6plus` RAM by retiring Paperclip.
  - *Cons:* Loses structured multi-agent org hierarchy, per-agent cost budgets, persistent task/issue ownership, and board-level HITL approval governance already established across 3 companies.

## Decision Outcome

**Proposed option:** **Strict Boundary — n8n Owns Deterministic Pipelines; Paperclip Owns Agentic Planning, Budgets & HITL Approvals**

| Responsibility | Owner | Enforced Contract |
|---|---|---|
| Webhook ingestion (`changedetection`, GitHub, SaaS), cron polling, retries, backoff | **n8n** | Idempotent, deterministic workflows; no unauthenticated public triggers |
| HTML/API extraction, schema validation, deduplication, PII/untrusted-content sanitization | **n8n** | Raw crawl bodies stay out of Paperclip; output compact structured JSON |
| Bounded single-step LLM classification/extraction | **n8n → AI Gateway (ADR-0004)** | Low-cost model alias (`local-fast`), strict token cap, zero autonomous tool loops |
| Multi-step planning, cross-agent delegation, org goals & task ownership | **Paperclip** | Triggered only when judgment is needed; per-agent concurrency = 1 |
| Cost budgets, spend caps & human-in-the-loop (HITL) approvals | **Paperclip** | Mandatory board approval before external side effects (merges, sends, spend) |
| Repeatable side-effect execution after Paperclip approval | **Paperclip → Context Forge → n8n MCP** | Paperclip invokes approved n8n workflows via `/mcp-server/http` (`mcp-server-api` scope) rather than ad-hoc shell/curl scripts |
| Durable business evidence & system-of-record data | **External Authoritative Repos / DBs** (e.g., `Quazmoz/growth-os`) | Neither n8n SQLite nor Paperclip's embedded Postgres PVC is canonical business storage |

Mandatory operational rules:
1. **Ingress to Paperclip:** `changedetection` → `n8n` (filter/dedupe/policy check) → signed ClusterIP call to `http://paperclip.apps.svc.cluster.local:3100` **only** when a trigger crosses the judgment threshold.
2. **Restrictive permission defaults:** Every Paperclip agent with access to write-capable MCP tools or connectors must explicitly set a restrictive permission mode (`approve-paperclip` / `ask`)—never rely on the `v2026.1001.0` full-auto default.
3. **No duplicate orchestration:** Do not deploy a second n8n instance, and do not re-enable `openclaw`/`hermes-agent` for workloads already covered by this n8n + Paperclip boundary without a superseding ADR.

## Security & Operational Consequences

- **Positive:** Dramatically reduces prompt-injection surface (untrusted web/webhook data is sanitized deterministically before reaching an LLM); cuts token spend and prevents `orangepi6plus` OOMKills; gives every external side effect a human approval record.
- **Negative:** Two control planes to upgrade, monitor, and back up (n8n SQLite on `quinn-hpprobook430g6` + Paperclip embedded Postgres on `orangepi6plus`—noting Paperclip's single-disk durability caveat from ADR-0010).
- **Blast-Radius Impact:** If Paperclip is down or paused, deterministic n8n ingestion/collection continues running and queuing clean events without losing triggers. If an n8n webhook floods with noise, deterministic dedupe/rate-limits absorb the spike before waking any paid Paperclip agent.

## Verification / Failure Test

1. **Duplicate-event flood test (determinism check):** Send 10 identical `changedetection` payloads to the n8n ClusterIP webhook and verify n8n deduplicates them so **at most 1** task/wake is created in Paperclip (zero runaway agent wakes).
2. **HITL approval-gate negative test:** Assign a Paperclip agent a task requiring an external write (e.g., GitHub PR merge or outbound message) and verify execution halts in an approval-pending state until explicitly approved in the authenticated Paperclip board UI.
3. **Permission-mode audit:** Run the Paperclip organization verification script (`scripts/paperclip/reorganize.mjs` `verify`) and confirm no write-capable agent has an unset (full-auto) permission mode or unrestricted concurrency (`>1`).
