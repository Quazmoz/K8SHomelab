---
title: Keep Calico iptablesMarkMask out of Tailscale fwmark range
author: Quinn
date: 2026-12-20
branch: main
id: l-3f7831f8
scope: repo
status: active
src: agent
touches:
  - AGENT_CONTEXT.md
---

## Decided
- Patched Calico `FelixConfiguration/default` (`spec.iptablesMarkMask: 4278190080`, i.e. `0xff000000`) so Calico allocates packet marks in `0x01000000`–`0xff000000`, leaving `0x00ff0000` (`0x40000`/`0x80000`) exclusively to host-level `tailscaled` and `0x00004000` to `kube-proxy`.
- Installed host-level `tailscale` (`tailscaled.service`) on both `orangepi6plus` and `hpprobook` with persistent `net.ipv4.ip_forward = 1` and `tailscale-gro.service` (`rx-udp-gro-forwarding on`, `rx-gro-list off`).
- In the code: cluster `FelixConfiguration/default`, `AGENT_CONTEXT.md`, and node files `/etc/sysctl.d/99-tailscale.conf` (Pi) and `/etc/systemd/system/tailscale-gro.service` (both nodes).

## Tried and ruled out
- Keeping Calico's default `iptablesMarkMask` (`0xffff0000`): `cali-PREROUTING` marks all `-i cali+` pod packets with `0x80000/0x80000`, which collides directly with Tailscale's policy rule `5210: from all fwmark 0x80000/0xff0000 lookup main` and silently blackholes pod egress to `100.64.0.0/10` (`tailscale0`).
- Deploying the Tailscale Kubernetes Operator when only host/pod egress to a peer on a friend's tailnet is needed: unnecessary cluster/RAM/OAuth overhead compared to host-level `tailscaled` + Calico `cali-nat-outgoing` masquerading.

## Watch out
- Do not pass `--accept-routes=true` when running `tailscale up` on cluster nodes unless the peer tailnet's advertised routes are verified not to overlap `192.168.8.0/24`, `10.244.0.0/16`, or `10.96.0.0/12`.
- CoreDNS reads `/run/systemd/resolve/resolv.conf` (upstream `192.168.8.1`), not `systemd-resolved` (`127.0.0.53`), so pods reach `aibox` by Tailscale IP (`100.115.227.16`) immediately after `tailscale up`, while `*.tail2a17da.ts.net` inside pods requires adding a CoreDNS forward block for `tail2a17da.ts.net` (or a static K8s `Service`/`Endpoints`) after authentication.
