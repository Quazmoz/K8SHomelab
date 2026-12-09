---
title: "redroid on the Orange Pi needs MTE disabled at the host, and runs Android 14"
author: Quinn
date: 2026-12-09
branch: main
cost: { minutes: 44, tokens: 294189 }
id: l-c16d2a9e
scope: repo
status: active
src: agent
touches:
  - apps/base/kustomization.yaml
  - scripts/test_paused_ai_services.py
  - apps/base/android/android.yaml
  - apps/base/android/kustomization.yaml
  - apps/base/android/README.md
  - apps/base/homepage/manifests.yaml
  - scripts/test_homepage_inventory.py
---

## Decided
redroid Android devices run on orangepi6plus (arm64, freed by pausing openclaw) as Android 14 64only, reached only through kubectl port-forward and adb. The host needs two persistent settings: the binder_linux module (no devices= param, so each pod gets its own binderfs) and the sysctl abi.tagged_addr_disabled=1. The CIX P1 advertises MTE (mte/mte3 hwcaps). Android's bionic turns on heap tagging, the tagging faults asynchronously, and bpfloader dies. The sysctl makes the MTE prctl fail, so bionic falls back to untagged heaps. Host userspace does not use MTE. The user approved this host change on 2026-12-09.
Every Homepage service card that should show Kubernetes pod status or stats sets namespace, app and podSelector. The v2.9.1 frontend renders the status dot and stats only when the card has `app`. A podSelector replaces the label matching but does not trigger rendering.

## Tried and ruled out
"received signal 38" is not an external kill. A filtered signal_generate ftrace showed bpfloader sending it to itself via rt_tgsigqueueinfo with si_code 8 (SEGV_MTEAERR). Bionic reserves __SIGRTMIN+6 so that init can see a death caused by an async MTE fault. Booting a single replica gave the same result, so parallel boots were not interfering. Neither MEMTAG_OPTIONS=off in the container env nor redroid boot args persist.arm64.memtag.default=off and arm64.memtag.process.bpfloader=off had any effect. Android 16 got past bpfloader once MTE was off, but surfaceflinger aborts in Skia software rendering (no GPU, ANGLE + pastel). The Android 16 Tethering bpfloader theory was wrong; it was the same MTE cause.
Calling /api/kubernetes/status/<group>/<card name> is the wrong way to test. The real routes are /api/kubernetes/status/<namespace>/<app>?podSelector=... and the matching /stats route. A wrong path shows up as a label-selector 400 in the Homepage logs, not as a missing card.

## Watch out
Android init in a privileged pod writes the host's global tracefs (it set tracing_on=0). Use a private /sys/kernel/tracing/instances/<name> when tracing. Android init logs land in the host dmesg, which is the only place to read them while the pod reboot-loops. iptables-restore "unable to initialize table filter" errors from netd are harmless. ADB is an unauthenticated root shell in a privileged pod: keep the deny-ingress NetworkPolicy and never expose port 5555 through a Service or LoadBalancer.

In the code: apps/base/android/android.yaml, apps/base/android/README.md; host files /etc/modules-load.d/redroid.conf and /etc/sysctl.d/90-redroid.conf on orangepi6plus.
The existing Apps Workloads and System Workloads cards have no `app`, so they probably show no live stats. Memory stats for redroid pods read about 24 MB because Android init moves its processes into its own cgroups. Bump checksum/config on the Deployment whenever the ConfigMap changes, or the pod keeps the old config. Right after a rollout, /api/services can return empty for a few seconds.

In the code: apps/base/homepage/manifests.yaml ("Android Devices" card, checksum/config annotation); verify with curl -H "Host: homepage.k8s.local" http://192.168.8.40/api/kubernetes/status/apps/android?podSelector=app%3Dandroid
