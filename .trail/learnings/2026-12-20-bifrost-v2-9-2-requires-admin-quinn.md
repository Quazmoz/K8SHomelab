---
title: Bifrost v2.9.2 requires admin bootstrap and explicit Virtual Key key_ids
author: Quinn
date: 2026-12-20
branch: main
id: l-22de617b
scope: repo
status: active
src: agent
touches:
  - AGENT_CONTEXT.md
  - README.md
  - apps/base/bifrost/helm-release.yaml
  - apps/base/bifrost/ingress.yaml
  - apps/base/bifrost/networkpolicy.yaml
  - apps/base/authentik/authentik-deployment.yaml
  - apps/base/homepage/manifests.yaml
---

## Decided
- Bootstrap `bifrost.authConfig` with SOPS-encrypted `bifrost-admin-credentials` in `apps/base/bifrost/helm-release.yaml` (defense-in-depth behind Authentik ForwardAuth) and whitelist `/metrics` internally via `bifrost.client.whitelistedRoutes: ["/metrics"]` while blocking `/metrics` with HTTP 403 on `apps/base/bifrost/ingress.yaml`.
- Bind Bifrost Virtual Keys (`vk-openwebui`, `vk-n8n`, `vk-paperclip`) with explicit provider `key_ids` AND `allowed_models: ["*"]`, and keep offline providers (`ollama` on `aibox` `100.115.227.16:11434`) disabled when powered off so `/v1/models` does not 504-timeout.

## Tried and ruled out
- Running Bifrost v2.9.2 with `bifrost.authConfig.isEnabled: false` and no `setup_token`: v2.9.2 enters setup-lock mode and returns HTTP 403 on `/api/*` and `/metrics`.
- Creating Virtual Keys with `allowed_models: []` or without `key_ids`: Bifrost stores `allow_all_keys: false` and `keys: []`, rejecting chat completions with `model_blocked` / `no_key_supports_model` and returning 0 models on `/v1/models`.
- Upgrading Authentik directly from `2025.12.0` to `2026.8.3`: Authentik rejects major-version skips; re-enabling a previously commented-out resource also leaves `authentik-media-local-pv` (`Retain`) in `Released` state until `spec.claimRef` is cleared.

## Watch out
- In the code: `apps/base/bifrost/helm-release.yaml`, `apps/base/bifrost/ingress.yaml`, `apps/base/bifrost/networkpolicy.yaml`, `apps/base/authentik/authentik-deployment.yaml`, `apps/base/homepage/manifests.yaml`.
- Keep `/outpost.goauthentik.io` on a separate unauthenticated Ingress (`bifrost-authentik-outpost`) to avoid ForwardAuth redirect loops.
