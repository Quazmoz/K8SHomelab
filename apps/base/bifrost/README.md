# Bifrost OSS — LLM Inference Plane

## Overview

[Bifrost OSS](https://github.com/maximhq/bifrost) is the cluster's dedicated **LLM-only AI Gateway** ([ADR-0004](../../../docs/adr/0004-dedicated-ai-gateway.md)). It centralizes upstream LLM provider credentials, cloud-to-local failover (`aibox`), scoped per-app Virtual Keys, dollar/token budgets, and Prometheus metrics—while strictly preserving **IBM ContextForge** (`apps/base/mcp-servers/contextforge/`) as the independent MCP & Tool Governance Plane ([ADR-0006](../../../docs/adr/0006-mcp-governance-and-identity-propagation.md)).

## Access & Auth Split

| Surface | URL | Authentication |
|---------|-----|----------------|
| **Human Admin UI** | `https://bifrost.k8s.local` | Authentik ForwardAuth SSO (fail-closed) |
| **Cluster Inference API** | `http://bifrost.apps.svc.cluster.local:8080/v1` | Bifrost Virtual Keys (`enforceAuthOnInference: true`) |
| **Metrics** | `http://bifrost.apps.svc.cluster.local:8080/metrics` | In-cluster Prometheus scrape (`prometheus.io/scrape: "true"`) |

## Configuration Summary

| Setting | Value |
|---------|-------|
| **Helm Chart** | `bifrost` (`2.1.54`) from `https://maximhq.github.io/bifrost/helm-charts` |
| **Container Image** | `docker.io/maximhq/bifrost:v2.9.2` (pinned multi-arch) |
| **Replicas** | `1` (pinned to `quinn-hpprobook430g6`) |
| **Database** | Shared PostgreSQL (`postgres-service:5432`, DB `bifrost`) |
| **Resources** | Requests: `100m` / `128Mi`, Limits: `1000m` / `512Mi` |
| **Plugins** | `telemetry`, `logging`, `governance` (MCP explicitly disabled) |
| **Virtual Keys** | `vk-openwebui` (\$20/1M, Free→Paid), `vk-n8n` (\$10/1M, Free-only Gemini), `vk-paperclip` (\$25/1M, Free→Paid) |
| **Gemini Failover** | `Free tier` (`weight: 1`) → `Paid Tier` (`weight: 0`, `env.GEMINI_API_KEY`) with `max_retries: 2` |
| **Graceful Drain** | `terminationGracePeriodSeconds: 60` + `preStop: sleep 15` |

## Secrets Setup (SOPS + Age)

Never commit plaintext secrets. Create encrypted manifests from the templates:

```bash
# 1. Encryption key + upstream provider keys
cp apps/base/bifrost/bifrost-secrets.secret.yaml.template apps/base/bifrost/bifrost-secrets.secret.enc.yaml
# Generate key: openssl rand -base64 32
# Edit bifrost-secrets.secret.enc.yaml with your encryption key and provider API keys, then:
sops -e -i apps/base/bifrost/bifrost-secrets.secret.enc.yaml

# 2. Scoped consumer Virtual Keys (after creating vk-openwebui, vk-n8n, vk-paperclip in Bifrost UI)
cp apps/base/bifrost/bifrost-consumer-keys.secret.yaml.template apps/base/bifrost/bifrost-consumer-keys.secret.enc.yaml
# Edit bifrost-consumer-keys.secret.enc.yaml with the generated Virtual Keys, then:
sops -e -i apps/base/bifrost/bifrost-consumer-keys.secret.enc.yaml
```

Then uncomment both `*.secret.enc.yaml` entries in `apps/base/bifrost/kustomization.yaml`.

## Verification

```bash
# Release & pod status
kubectl -n apps get helmrelease bifrost
kubectl -n apps get deploy,svc,pods,ingress,networkpolicy -l app.kubernetes.io/name=bifrost

# Verify unauthenticated inference is rejected (expect HTTP 401)
kubectl -n apps run bifrost-auth-test --rm -it --restart=Never \
  --labels="app=openwebui" --image=curlimages/curl -- \
  curl -i -s -X POST http://bifrost.apps.svc.cluster.local:8080/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{"model":"openai/gpt-4o-mini","messages":[{"role":"user","content":"ping"}]}'

# Verify Admin UI is gated by Authentik ForwardAuth (expect 302 redirect or 502/503 if Authentik is paused)
curl -kI https://bifrost.k8s.local/
```
