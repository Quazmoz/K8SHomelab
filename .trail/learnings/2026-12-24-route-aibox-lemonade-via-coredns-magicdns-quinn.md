---
title: Route aibox Lemonade via CoreDNS MagicDNS forward and Bifrost keyless OpenAI provider
author: Quinn
date: 2026-12-24
branch: main
id: l-7f77c7b8
scope: repo
status: active
src: agent
touches:
  - apps/base/bifrost/networkpolicy.yaml
---

## Decided
- Enrolled both `orangepi6plus` (`100.110.97.88`) and `quinn-hpprobook430g6` (`100.96.116.43`) onto the `ldankwah26@gmail.com` tailnet with `tailscale up --accept-routes=false`.
- Added a `tail2a17da.ts.net:53` block forwarding to `100.100.100.100` (Tailscale MagicDNS) in live `kube-system/coredns` ConfigMap so pods resolve `aibox.tail2a17da.ts.net` (`100.115.227.16`) with valid Tailscale Serve HTTPS TLS on `:443`.
- Added Bifrost custom provider `lemonade` (`custom_provider_config.base_provider_type: "openai"`, `is_key_less: true`, `network_config.base_url: "https://aibox.tail2a17da.ts.net"`, timeout `300s`, `max_retries: 0`) and attached it (`allowed_models: ["*"]`) to `vk-openwebui`, `vk-n8n`, and `vk-paperclip` while preserving `vk-n8n`'s Gemini Free-tier-only key binding.
- In the code: `apps/base/bifrost/networkpolicy.yaml` (already permits `100.115.227.16/32:443`), live `kube-system/coredns` ConfigMap, and Bifrost Postgres `config_providers` / `governance_virtual_keys`.

## Tried and ruled out
- Connecting to `aibox` on `:11434` (old Ollama provider) or `:8000`/`:8080`: `aibox` exposes Lemonade via Tailscale Serve HTTPS on `:443` (`https://aibox.tail2a17da.ts.net`) rather than plain HTTP ports.
- Adding `/v1` to Bifrost `network_config.base_url`: Bifrost's OpenAI base provider appends `/v1/models` and `/v1/chat/completions` automatically, so `base_url` must be `https://aibox.tail2a17da.ts.net` without `/v1`.

## Watch out
- Unlike keyed Bifrost providers (which require explicit `key_ids` on Virtual Keys), keyless custom providers (`is_key_less: true`) work on Virtual Keys with `keys: []` and `allowed_models: ["*"]`.
- `kube-system/coredns` is kubeadm-managed outside Flux GitOps; preserve the `tail2a17da.ts.net:53` forward block across future `kubeadm upgrade` runs.
- Keep `max_retries: 0` on local inference providers so unreachable Tailscale peers fail fast rather than amplifying `/v1/models` timeouts.
