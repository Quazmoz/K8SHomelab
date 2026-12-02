---
title: Check the etcd prerequisite before the Kubernetes 1.37 hop
author: Quinn
date: 2026-12-02
branch: main
id: l-82592111
scope: repo
status: active
src: agent
---

## Decided

The December 2026 kubeadm path was Kubernetes 1.35.9 to 1.36.7 to 1.37.3. The first hop selected etcd 3.6.8, but the next hop selected 3.7.0. Etcd's upgrade guide requires 3.6.11 or later. After both kubelets and workloads passed the 1.36.7 checks, take a protected etcd snapshot, stage the official etcd 3.6.11 image, and switch the single stacked member using an atomic static-pod manifest update. Confirm the authenticated endpoint reports 3.6.11, that the API is ready, and that etcd has no alarms. Take a fresh snapshot on 3.6.11 before the 1.37 hop. https://etcd.io/docs/v3.7/upgrades/upgrade_3_7/

## Tried and ruled out

The first-hop default etcd tag falls below the second-hop prerequisite. Check the live etcd server version and the exact next kubeadm plan together. A server can accept a health proposal before the Kubernetes API reconnects. Wait for both authenticated etcd health and full API readiness before running the next command.

## Watch out

On the HP worker Redis and Alertmanager hold state in emptyDir volumes. Preserve those pods during the node drain and compare their UIDs and container restart counts afterward. Check that Pushgateway has no active metric groups before any eviction. Apply disruption budgets during evictions. Keep cri-tools installed for recovery because the newer Kubernetes packages can leave it marked for automatic removal.

In the code: the temporary etcd image change affects /etc/kubernetes/manifests/etcd.yaml on orangepi6plus. Use a temporary file outside the watched manifests directory and keep the previous manifest beside the validated snapshot. The worker drain used --pod-selector='app.kubernetes.io/name notin (redis,alertmanager)'. Recovery directories are under /var/backups/homelab-kubernetes-20261202 on each node.
