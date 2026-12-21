---
title: Strip nonce from Authentik 2026.8.3 OAuth access tokens for Context Forge
author: Quinn
date: 2026-12-21
branch: main
id: l-0029a7e7
scope: repo
status: active
src: agent
touches:
  - apps/base/authentik/AI_CONTEXT.md
  - apps/base/authentik/README.md
  - apps/base/authentik/authentik-deployment.yaml
---

## Decided
- Mounted `authentik-oidc-patch` (`sitecustomize.py` via `PYTHONPATH=/etc/authentik-patch`) on `authentik-server` in `apps/base/authentik/authentik-deployment.yaml` so `IDToken.to_access_token()` strips `nonce` and `at_hash` while `IDToken.to_jwt()` preserves `nonce` on OIDC ID tokens.
- Authentik 2026.8.3 copies `authorization_code.nonce` onto `AccessToken.id_token` and omits `final.pop("nonce", None)` in `to_access_token()`, which triggers IBM Context Forge v1.1.3's ID-token replay guard (`Rejecting OIDC ID token masquerading as OAuth access token (claims=['nonce'])`) and bounces `context-forge-web-ui` SSO logins back to `/login`.

## Tried and ruled out
- Disabling or weakening Context Forge's `nonce`/`at_hash` guard: would allow OIDC ID tokens to be replayed as OAuth access tokens.
- Overwriting upstream `/authentik/providers/oauth2/id_token.py` via ConfigMap: fragile across Authentik image upgrades; the `MetaPathFinder` import hook is upgrade-safe.

## Watch out
- In the code: `apps/base/authentik/authentik-deployment.yaml` (`authentik-oidc-patch` ConfigMap, `PYTHONPATH=/etc/authentik-patch`). Remove once upstream Authentik pops `nonce` in `IDToken.to_access_token()`.
