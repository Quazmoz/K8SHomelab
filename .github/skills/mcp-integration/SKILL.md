---
name: mcp-integration
description: "Work with MCP (Model Context Protocol) servers in the K8S homelab. USE FOR: adding new MCP servers, configuring IBM Context Forge, connecting MCP tools to OpenWebUI, troubleshooting MCP connectivity, understanding MCP architecture, GroupMe/Azure/ClickUp/Kubernetes/Postgres/Ansible/n8n MCP servers, updating MCP server images, rotating MCP secrets, fixing MCP tool failures in OpenWebUI. Use this skill when the user mentions MCP, Context Forge, tool calling from OpenWebUI, or any of the specific MCP servers (GroupMe, Azure, ClickUp, Kubernetes, Postgres, Ansible, n8n)."
---

# MCP Integration Skill

## When to Use

- Adding a new MCP server to the cluster
- Configuring the IBM Context Forge gateway and Web UI
- Connecting MCP tools to OpenWebUI
- Debugging MCP server connectivity or tool failures
- Rotating secrets or updating MCP server images
- Understanding the MCP architecture

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                             OpenWebUI                                   │
│           (All MCP tools connected exclusively via Context Forge)       │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ Streamable HTTP (/servers/<id>/mcp)
┌──────────────────────────────────▼──────────────────────────────────────┐
│                     IBM Context Forge (v1.1.3)                          │
│              http://context-forge.apps.svc.cluster.local:4444           │
│                       Web UI: http://mcp.k8s.local                      │
└───┬──────────┬──────────┬──────────┬──────────────┬──────────────┬──────┘
    │          │          │          │              │              │
┌───▼───┐  ┌───▼───┐  ┌───▼───┐  ┌───▼──────┐  ┌───▼──────┐  ┌───▼───┐
│ Azure │  │ClickUp│  │GroupMe│  │Kubernetes│  │ Postgres │  │  n8n  │
│  Go   │  │  MCP  │  │Backend│  │MCP v0.2.0│  │DBHub 2.3 │  │Native │
│:8080  │  │ :5000 │  │ :5000 │  │  :8080   │  │  :8000   │  │ :5678 │
└───────┘  └───────┘  └───────┘  └──────────┘  └──────────┘  └───────┘
```

## Single Gateway: IBM Context Forge

| Feature | IBM Context Forge |
|---------|-------------------|
| Purpose | Central MCP gateway with virtual servers, SSRF allowlist, and per-user header passthrough |
| Gateway Image | `ghcr.io/ibm/mcp-context-forge:v1.1.3` (digest-pinned) |
| Web UI Image | `ghcr.io/contextforge-org/contextforge-web-ui:0.4.0` (digest-pinned) |
| Ports | `4444` (gateway API/MCP), `3000` (Web UI BFF) |
| URL | `http://mcp.k8s.local` |
| Nodes | `quinn-hpprobook430g6` (gateway), `orangepi6plus` (Web UI, Kubernetes MCP, Postgres MCP) |
| Auth | Platform admin login, JWT tokens, `X-Upstream-Authorization` / `X-Authenticated-User` header passthrough |
| Config | Managed via Context Forge Web UI / Admin API (backed by PostgreSQL) |
| Database | PostgreSQL (`context_forge`) |
| Cache | Redis (`redis.apps.svc.cluster.local:6379/0`; Web UI uses `/1`) |
| RBAC | Yes (`context-forge-cluster-reader`, plus read-only `kubernetes-mcp-cluster-reader`) |

All MCP servers must expose native Streamable HTTP (or SSE) internally as ClusterIP Services and register behind IBM Context Forge.

## Directory Structure

```
apps/base/mcp-servers/
├── kustomization.yaml                        # Flux Kustomize resources
├── README.md                                 # Detailed MCP guide
├── AI_CONTEXT.md                             # AI context
├── contextforge/
│   ├── context-forge.yaml                    # IBM Context Forge API gateway, service, ingress
│   ├── context-forge-web-ui.yaml             # ContextForge Web UI BFF+SPA
│   ├── context-forge-rbac.yaml               # K8s API access
│   ├── context-forge-servers.yaml            # Documented gateway & virtual server inventory
│   ├── context-forge-auth.secret.enc.yaml    # AUTH_ENCRYPTION_SECRET (SOPS)
│   ├── context-forge-secrets.secret.enc.yaml # Admin/JWT secrets (SOPS)
│   ├── groupme-backend.yaml                  # GroupMe MCP backend
│   ├── groupme-netpol.yaml                   # Network policy
│   ├── clickup-mcp-server.yaml               # ClickUp MCP backend
│   ├── azure-mcp-go-deployment.yaml          # Azure Go MCP backend
│   ├── kubernetes-mcp-server.yaml            # Read-only Kubernetes MCP backend
│   └── postgres-mcp.yaml                     # Read-only multi-DB Postgres MCP backend
├── ansible-mcp/                              # Disabled Ansible MCP server
└── legacy/                                   # Disabled/reference resources
```

## Procedure: Add a New MCP Server

### Step 1: Expose native Streamable HTTP internally

Deploy the MCP server as a ClusterIP-only Deployment + Service in namespace `apps` (do not expose backends directly via Ingress).

### Step 2: Create the deployment

For a new standalone MCP server:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: <mcp-name>-mcp
  namespace: apps
  labels:
    app: <mcp-name>-mcp
spec:
  replicas: 1
  selector:
    matchLabels:
      app: <mcp-name>-mcp
  template:
    metadata:
      labels:
        app: <mcp-name>-mcp
    spec:
      containers:
        - name: <mcp-name>-mcp
          image: <image>:<tag>
          ports:
            - containerPort: 5000
          env:
            - name: MCP_TRANSPORT
              value: "sse"        # or "http", "stdio"
          resources:
            requests:
              memory: "128Mi"
              cpu: "50m"
            limits:
              memory: "512Mi"
              cpu: "500m"
---
apiVersion: v1
kind: Service
metadata:
  name: <mcp-name>-mcp
  namespace: apps
spec:
  selector:
    app: <mcp-name>-mcp
  ports:
    - port: 5000
      targetPort: 5000
```

### Step 3: Register with IBM Context Forge

1. Register the backend gateway (`http://<mcp-name>-mcp.apps.svc.cluster.local:<port>/mcp`) via the Context Forge Web UI at `http://mcp.k8s.local` (or Admin API).
2. Create a Virtual Server wrapping the gateway's tools.
3. Document the gateway and Virtual Server ID in `apps/base/mcp-servers/contextforge/context-forge-servers.yaml`.

### Step 4: Connect to OpenWebUI

1. Go to OpenWebUI → Admin Panel → Settings → External Tools
2. Add a new MCP (Streamable HTTP) connection pointing to `http://context-forge.apps.svc.cluster.local:4444/servers/<virtual-server-id>/mcp`

### Step 5: Add to kustomization

Add the new manifest to `apps/base/mcp-servers/kustomization.yaml`.

## Secrets Required

| Secret | Used By | Contains |
|--------|---------|----------|
| `context-forge-secrets` | Context Forge | Admin credentials, JWT secret |
| `context-forge-auth` | Context Forge | `AUTH_ENCRYPTION_SECRET` |
| `azure-mcp-credentials` | Azure MCP | Azure subscription, tenant, client ID/secret |
| `clickup-mcp-credentials` | ClickUp MCP | ClickUp API token |
| `groupme-mcp-secret` | GroupMe MCP | Internal auth token |
| `n8n-mcp-credentials` | Context Forge (n8n gateway) | n8n `mcp-server-api` bearer token |
| `postgres-credentials` | Context Forge & Postgres MCP | PostgreSQL password |
| `ansible-mcp-secrets` | Ansible MCP (disabled) | SSH keys, inventory |

All secrets are SOPS-encrypted with `.secret.enc.yaml` suffix. Templates are in `.yaml.template` files.

## Network Policies

GroupMe MCP has a `NetworkPolicy` restricting egress to:
- PostgreSQL (token storage)
- GroupMe API (external)
- DNS (kube-system)

Apply similar policies for new MCP servers handling sensitive data.

## RBAC Pattern

For MCP servers that need Kubernetes API access:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: <mcp-name>-sa
  namespace: apps
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: <mcp-name>-role
rules:
  - apiGroups: [""]
    resources: ["pods", "services", "namespaces"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: <mcp-name>-binding
subjects:
  - kind: ServiceAccount
    name: <mcp-name>-sa
    namespace: apps
roleRef:
  kind: ClusterRole
  name: <mcp-name>-role
  apiGroup: rbac.authorization.k8s.io
```

## Debugging MCP Issues

```bash
# Check all MCP pods
kubectl get pods -n apps | grep -E "mcp|context-forge|groupme|clickup|azure|kubernetes-mcp|postgres-mcp"

# Context Forge gateway & Web UI logs
kubectl logs -n apps -l app=context-forge --tail=50
kubectl logs -n apps -l app=context-forge-web-ui --tail=50

# Test Context Forge gateway health from within cluster
kubectl run -it --rm curl-test --image=curlimages/curl --restart=Never -- \
  curl -v http://context-forge.apps.svc.cluster.local:4444/health

# Test individual MCP backend health (e.g., Kubernetes MCP)
kubectl run -it --rm curl-test --image=curlimages/curl --restart=Never -- \
  curl -v http://kubernetes-mcp-server.apps.svc.cluster.local:8080/healthz
```

### Common Issues

| Symptom | Cause | Fix |
|---------|-------|-----|
| Tools not appearing in OpenWebUI | Server not registered in Context Forge | Register backend gateway & Virtual Server in Context Forge (`http://mcp.k8s.local`) |
| MCP backend blocked by SSRF check | Backend IP outside `SSRF_ALLOWED_NETWORKS` | Verify `SSRF_ALLOWED_NETWORKS` includes `10.96.0.0/12` and `10.244.0.0/16` |
| MCP server CrashLoop | Missing secret/env var | Check logs, verify all secrets exist |
| Slow responses | Resource limits too low | Increase memory/CPU limits |
| GroupMe token expired | Token rotation needed | Update per-user token / `X-Upstream-Authorization` header |
| Context Forge DB error | PostgreSQL down or schema mismatch | Check postgres pod, check `context_forge` DB exists |

## Updating an MCP Server Image

```bash
# 1. Edit the deployment file with the new image tag
# 2. Commit and push
git add -A && git commit -m "Update <mcp-name> to <version>" && git push

# 3. Force reconcile
flux reconcile kustomization apps --with-source

# 4. Watch rollout
kubectl rollout status deployment/<mcp-name>-mcp -n apps
```
