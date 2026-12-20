# ADR-0008: Agent Observability, OpenTelemetry Pipelines & Immutable Audit Trails

- **Status:** `Proposed`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/phoenix/phoenix-deployment.yaml`, `apps/base/alloy/helm-release.yaml`, `apps/base/openwebui/openwebui-deployment.yaml`, `apps/base/paperclip/paperclip.yaml`, `apps/base/loki/`, `apps/base/backups/`, `apps/base/kustomization.yaml`

---

## Context & Problem Statement

Today our AI observability pipeline is half-wired and blind:
- **Phoenix is paused (`replicas: 0`):** `apps/base/kustomization.yaml` scaled `phoenix` (`arizephoenix/phoenix:version-20.19.0`, backed by `postgres-service` `phoenix` DB) to `0` on `2026-10-19` to save RAM, yet `openwebui`, `paperclip` (which even runs an `install-otel` initContainer to cache 5 OTel packages on its PVC), and `alloy` are **still exporting OTLP traces** to `phoenix.apps.svc.cluster.local:4317`, causing silent trace loss and retry noise.
- **Direct-to-backend fragmentation:** `openwebui` and `paperclip` bypass `alloy` and talk directly to `phoenix:4317`, so there is no single OTLP processor for secret/PII redaction, trace sampling, or metric extraction.
- **Missing trace coverage across tool hops:** `n8n`, IBM Context Forge (`context-forge`), MCP backends, and the planned AI Gateway (ADR-0004) are not yet emitting correlated W3C `traceparent` spans—making it impossible to trace a single prompt end-to-end (`User → OpenWebUI/Paperclip → AI Gateway → LLM → Context Forge → MCP Server`).
- **No immutable audit boundary or eval gate:** Phoenix is an operational trace store (and `postgres` superuser access can mutate it), not a tamper-evident security audit log, and prompt/model/MCP changes ship with zero automated regression evaluations.

## Decision Drivers

- **Security & Auditability:** Every LLM call and MCP tool invocation must produce an attributable, tamper-resistant audit record (`trace_id`, caller `sub`, model, token count, tool name, arguments hash, policy decision, approval ID) without leaking raw secrets/passwords into trace bodies.
- **Blast Radius:** If Phoenix is paused or restarts, AI apps must **not** stall or drop security audit logs—telemetry must buffer/fan out cleanly via Grafana Alloy.
- **GitOps Compatibility:** Reuse existing `apps/base/phoenix/`, `apps/base/alloy/`, `apps/base/loki/`, and `apps/base/prometheus/`—zero net-new observability databases.
- **Homelab RAM/CPU Limits:** Re-enabling Phoenix adds `256Mi` request / `1Gi` limit on `quinn-hpprobook430g6` (already provisioned with 5Gi PVC and `phoenix` DB); keep Alloy within `128Mi`–`512Mi`.
- **Cost & Licensing:** 100% self-hosted OSS (Arize Phoenix, OpenTelemetry, Grafana Alloy/Loki/Prometheus).

## Considered Options

- **Option 1: Restore Phoenix + Unified Grafana Alloy OTLP Fan-Out + Loki Audit Stream + Eval Gates (Chosen)**
  - *Pros:* Reuses already-deployed manifests, PVCs, and Postgres `phoenix` DB; Alloy provides a single OTLP choke point (`4317`/`4318`) for redacting auth headers/secrets, exporting LLM spans to Phoenix, RED/token metrics to Prometheus, and structured audit events to Loki (90-day retention + daily backups); Phoenix natively supports OpenInference semantic conventions and golden-set evals.
  - *Cons:* Adds ~256–512 MiB active RAM on `quinn-hpprobook430g6` when Phoenix returns to `replicas: 1`; requires configuring OTel instrumentation on `ai-gateway`, `context-forge`, and `n8n` plus enforcing trace retention pruning on `phoenix` DB to protect the shared disk (ADR-0010).
- **Option 2: Migrate to Langfuse v3**
  - *Pros:* Rich prompt management and UI.
  - *Cons:* Already replaced by Phoenix (`phoenix-deployment.yaml` explicitly notes Phoenix replaced Langfuse) because Langfuse v3 requires ClickHouse + Redis + S3/MinIO + Postgres—far exceeding our homelab RAM budget.
- **Option 3: Logs-Only (Loki + Grafana, Leave Phoenix at `replicas: 0`)**
  - *Pros:* Saves ~256–512 MiB RAM.
  - *Cons:* Flat pod logs cannot reconstruct multi-hop agent span trees, measure per-step latency/token breakdowns, or run automated LLM/tool-safety eval suites.

## Decision Outcome

**Proposed option:** **Bring Phoenix Back Online (`replicas: 1`) Behind a Unified Grafana Alloy OTLP Collector & Dual-Sink Audit Architecture**

1. **Restore & harden Phoenix (`apps/base/kustomization.yaml` + `apps/base/phoenix/`):**
   - Flip `phoenix` override from `count: 0` to `count: 1`, digest-pin the `arizephoenix/phoenix` image, switch from `postgres` superuser to a dedicated `phoenix` DB role, and configure automated trace retention pruning (e.g., 14–30 days) to prevent unbounded `postgres` PVC growth.
2. **Unified Alloy OTLP ingestion (`apps/base/alloy/helm-release.yaml`):**
   - Repoint `openwebui` and `paperclip`—and wire `ai-gateway` (ADR-0004), `context-forge` (ADR-0006), `n8n`, and MCP backends—to export OTLP (`4317` gRPC / `4318` HTTP) to **Grafana Alloy** (`alloy.apps.svc.cluster.local`) instead of directly to Phoenix.
   - Add an `otelcol.processor.attributes` / redaction stage in Alloy that strips `authorization`, `x-upstream-authorization`, `cookie`, and secret regex patterns before spans leave Alloy.
   - Propagate W3C `traceparent` across `OpenWebUI / Paperclip / n8n → AI Gateway → Context Forge → MCP Backend` so one `trace_id` links the entire execution graph.
3. **Immutable Audit Trail Separation:**
   - **Operational traces → Phoenix:** Full OpenInference prompt/completion/tool span trees for debugging, latency profiling, and evals.
   - **Security/decision audit events → Loki (+ daily off-pod archive via `apps/base/backups/`):** Structured JSON audit records emitted by `ai-gateway`, `context-forge`, and `paperclip` containing `timestamp`, `trace_id`, `caller_sub`, `model`, `prompt_tokens`, `completion_tokens`, `mcp_server`, `tool_name`, `args_sha256`, `policy_decision`, and `approval_id`. Because workloads only hold append-only push access via Alloy (no delete access to Loki or backup SD card), compromised agents cannot erase their own tracks.
4. **Automated Eval Gates in Phoenix:**
   - Maintain a versioned golden dataset in Git covering: (a) prompt-injection refusal, (b) unauthorized MCP tool-call denial, (c) RAG faithfulness/citation accuracy, and (d) deterministic routing regressions.
   - Run Phoenix evals against staging/new model aliases in `ai-gateway` before flipping production model routes or MCP server upgrades in GitOps.

## Security & Operational Consequences

- **Positive:** Full end-to-end visibility across every agent hop; central PII/secret redaction in Alloy; tamper-resistant audit logs survive Phoenix restarts or pauses; measurable quality/safety gates replace "vibe-check" model upgrades.
- **Negative:** Reclaims ~256–512 MiB RAM on `quinn-hpprobook430g6` for Phoenix and increases write volume on shared `postgres-service` and `loki` PVCs.
- **Blast-Radius Impact:** If Phoenix crashes or is paused again during a RAM crunch, Alloy drops/buffers trace export gracefully while Loki audit logs and Prometheus metrics keep recording uninterrupted—and zero AI applications block on trace export.

## Verification / Failure Test

1. **End-to-end trace correlation check:** Trigger one tool-using chat in OpenWebUI (or a Paperclip task via n8n/MCP), query Phoenix (`http://phoenix.k8s.local`), and confirm a single `trace_id` contains child spans for the orchestrator, `ai-gateway`, `context-forge`, and the target MCP server.
2. **Secret-redaction negative test:** Send a test request carrying a synthetic `Authorization: Bearer canary-secret-123` header and confirm `canary-secret-123` appears **nowhere** in Phoenix span attributes or Loki logs.
3. **Phoenix outage resilience test:** Scale `phoenix` to `0`, run a prompt + MCP tool call, and verify: (a) the user request succeeds without latency spike, and (b) the structured audit record still lands in Loki.
4. **Eval gate check:** Execute the Phoenix golden-set eval job against a deliberately weakened system prompt and verify the gate fails with a non-zero exit code.
