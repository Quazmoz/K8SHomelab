---
title: Operator machine lacks flux CLI; nodes are SSH-reachable via config aliases
author: Quinn
date: 2026-12-16
branch: main
id: l-5fdd5883
scope: repo
status: active
src: agent
---

## Decided
The operator machine has no `flux` CLI. Reconcile via the annotation the Flux operator watches: `kubectl annotate kustomization apps reconcile.fluxcd.io/requestedAt="$(date +%s)" --overwrite -n flux-system`, then read `.status.conditions[0].message` for the applied revision.

## Tried and ruled out
Guessing SSH usernames (`quinn@`, `root@`) on the nodes fails with publickey errors. `~/.ssh/config` already defines working aliases: `orangepi6plus`/`homelab-cp` (user `quinnfavo`) and `hpprobook`/`homelab-worker` (user `quazmoz`), key `~/.ssh/homelab_ed25519`. Use the aliases.

## Watch out
The Pi's uplink resets large image pulls mid-transfer (`connection reset by peer`); kubelet backoff retry succeeded for the 3.3 GB paperclip image (~6 min). Watch the pod rather than concluding the pull is broken.
