# Authentik Identity Provider

## Overview

Authentik is a self-hosted identity provider (IdP) that provides SSO and forward-auth for protected services in the cluster. Runs as a server + worker pair.

## Access

- **URL:** [http://auth.k8s.local](http://auth.k8s.local)
- **Admin:** Initial setup via first-run wizard

## Components

| Component | Purpose |
|-----------|---------|
| Server | HTTP frontend (ports 9000/9443) |
| Worker | Background task processing |

## Configuration

| Setting | Value |
|---------|-------|
| **Image** | `ghcr.io/goauthentik/server:2026.8.3` |
| **Server Ports** | 9000 (HTTP), 9443 (HTTPS) |
| **Node** | `quinn-hpprobook430g6` (both) |
| **Server Resources** | Requests: 256Mi/100m, Limits: 2Gi/2000m |
| **Worker Resources** | Requests: 256Mi/100m, Limits: 1Gi/2000m |
| **Database** | PostgreSQL (`authentik` DB) |
| **Cache** | Redis (`redis.apps.svc.cluster.local:6379`) |
| **Media Storage** | 2Gi PVC |

## Files

| File | Purpose |
|------|---------|
| `kustomization.yaml` | Resource list |
| `authentik-deployment.yaml` | Server + Worker Deployments, Services |
| `authentik-pvc.yaml` | 2Gi media PVC |
| `authentik-configmap.yaml` | Environment configuration |
| `authentik-secrets.secret.enc.yaml` | SOPS-encrypted secrets (SECRET_KEY, PG password) |
| `authentik-secrets.yaml.template` | Template showing secret structure |

## Protected Services

- **Bifrost AI Gateway Admin UI (`https://bifrost.k8s.local`):** ForwardAuth proxy provider (`Bifrost Admin UI`) on the Embedded Outpost.
- **IBM Context Forge (`http://mcp.k8s.local`):** OIDC Provider `IBM Context Forge` (`client_id: context-forge`, RS256, `email_verified: True`, groups `homelab-admins` / `mcp-operators` / `mcp-readonly`) + RFC 8693 token exchange (`grant_type: urn:ietf:params:oauth:grant-type:token-exchange`, ownerless Actor `context-forge-gateway`) targeting `IBM Context Forge MCP Downstream` (`client_id: context-forge-mcp-downstream`). `authentik-oidc-patch` ConfigMap strips `nonce`/`at_hash` from OAuth access tokens (leaving ID tokens intact) so Context Forge v1.1.3 validates browser SSO sessions cleanly.
- **OpenWebUI (`http://openwebui.k8s.local`):** OIDC Provider `OpenWebUI` (`client_id: openwebui`), federated on `IBM Context Forge.jwt_federation_providers` for downstream OAuth identity alignment.

## Troubleshooting

```bash
# Check pods
kubectl get pods -n apps -l app=authentik

# View server logs
kubectl logs -n apps -l app=authentik,component=server --tail=50

# View worker logs
kubectl logs -n apps -l app=authentik,component=worker --tail=50
```
