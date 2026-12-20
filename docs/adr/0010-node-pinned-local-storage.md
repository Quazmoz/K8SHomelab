# ADR-0010: Node-Pinned Local PersistentVolumes & Flux Prune-Safe Pausing

- **Status:** `Accepted`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/local-storage/storage.yaml`, `apps/base/kustomization.yaml`, `apps/base/backups/`, `apps/base/growth-os-storage/`, `docs/GROWTH_OS_INFRASTRUCTURE.md`

---

## Context & Problem Statement

Stateful homelab workloads (`postgres`, `prometheus`, `grafana`, `loki`, `openwebui`, `n8n`, `paperclip`, `context-forge`, `qdrant`, `phoenix`, `changedetection`) require persistent storage across two local nodes with no SAN/NAS or distributed storage tier. Simultaneously, tight RAM on both nodes requires temporarily pausing heavy AI services (`phoenix`, `qdrant`, `openclaw`, `hermes-agent`) without losing their data under Flux's `prune: true`.

## Decision Drivers

- **Security:** Prevent accidental data destruction via `reclaimPolicy: Retain` and explicit Flux prune-safety; mount storage exporter PVCs read-only with no K8s API token (`apps/base/growth-os-storage/`).
- **Blast Radius:** Avoid distributed-storage split-brain or quorum loss on a 2-node cluster (where losing either node kills 3-node quorum systems like Rook-Ceph or Longhorn replication).
- **GitOps Compatibility:** Every `StorageClass` and `PersistentVolume` is declaratively defined in `apps/base/local-storage/storage.yaml` (and per-app PV manifests such as `apps/base/n8n/n8n-pv.yaml`).
- **Homelab RAM/CPU Limits:** Zero storage-plane RAM overhead (no Ceph OSDs or Longhorn managers); tier cold backup/archive data onto `slow-storage` (SD card) vs. `local-storage` (node SSD).
- **Cost:** Use existing local disks on `orangepi6plus` and `quinn-hpprobook430g6`.

## Considered Options

- **Option 1: Static Local `PersistentVolume`s (`local-storage` / `slow-storage`, `Retain`) + Node Pinning + `Recreate` Strategy (Chosen)**
  - *Pros:* Zero RAM/CPU storage overhead; native disk IOPS for Postgres/Prometheus/Loki; `persistentVolumeReclaimPolicy: Retain` protects directories on disk even if a PVC is accidentally removed; deterministic scheduling via `nodeAffinity`.
  - *Cons:* Workloads cannot float between nodes (strictly pinned to the node hosting their directory); `capacity` on local PVs is not an enforced filesystem quota—one runaway PVC can fill the shared backing filesystem; requires `strategy: Recreate` on RWO Deployments to avoid multi-attach/lock corruption during upgrades.
- **Option 2: Longhorn or Rook-Ceph Distributed Block Storage**
  - *Pros:* Replicated volumes and dynamic provisioning; pods can reschedule across nodes.
  - *Cons:* Requires 3 nodes for clean quorum and consumes 2–4+ GiB RAM + heavy Wi-Fi replication traffic across `quinn-hpprobook430g6`'s wireless link—unviable on this 2-node cluster.
- **Option 3: Dynamic `local-path-provisioner` with `Delete` Reclaim Policy**
  - *Pros:* No manual PV YAML boilerplate per app.
  - *Cons:* Default `Delete` policy paired with Flux `prune: true` turns an accidental Kustomize edit into immediate data loss; hides explicit host directory placement needed for host-level backups.

## Decision Outcome

**Chosen option:** **Static Node-Pinned Local PVs (`Retain`) + `Recreate` Deployments + `replicas: 0` Pausing**

1. **Storage tiers (`apps/base/local-storage/storage.yaml`):** Define `local-storage` (node SSD) and `slow-storage` (SD card cold data) with `provisioner: kubernetes.io/no-provisioner`, `volumeBindingMode: WaitForFirstConsumer`, and `reclaimPolicy: Retain`.
2. **Workload placement:** Databases, monitoring, OpenWebUI, n8n, Context Forge, and changedetection pin to `quinn-hpprobook430g6`; Paperclip (`20Gi` PV with embedded Postgres) and daily DB backup targets pin to `orangepi6plus`.
3. **RWO upgrade safety:** Stateful single-replica Deployments (`openwebui`, `n8n`, `context-forge`, `paperclip`) use `strategy: Recreate` so the old pod stops cleanly before the new pod mounts the RWO volume or runs schema migrations.
4. **Flux prune-safe pausing:** Temporarily disabled stateful apps stay in `apps/base/kustomization.yaml` under `resources:` and are scaled down via root `replicas: [{name: <app>, count: 0}]` so Flux never prunes their PVCs.

## Security & Operational Consequences

- **Positive:** Maximum RAM left for AI/observability workloads; zero distributed-storage split-brain risk; predictable host paths for backup scripts (`apps/base/backups/`) and per-directory disk-usage monitoring (`apps/base/growth-os-storage/`).
- **Negative:** No automatic node failover—if `quinn-hpprobook430g6` fails, all stateful apps on it are down until the disk is recovered. Paperclip's embedded Postgres shares the same 20Gi PVC on `orangepi6plus` and is **not** included in the shared `postgres-service` backup CronJob (`apps/base/backups/`), so it has no off-node DR yet (`apps/base/paperclip/README.md`).
- **Blast-Radius Impact:** Because local PVs share the host filesystem without hard quotas, unbounded growth in Loki, Prometheus, n8n SQLite, or Paperclip workspaces can exhaust disk space for all pods on that node.

## Verification / Failure Test

1. **Reclaim policy audit:** Confirm no local PV uses `Delete`:
   ```bash
   kubectl get pv -o custom-columns=NAME:.metadata.name,CLASS:.spec.storageClassName,RECLAIM:.spec.persistentVolumeReclaimPolicy,STATUS:.status.phase
   ```
2. **Paused-app PVC preservation check:** Verify paused apps have `0` running pods while their PVCs remain `Bound`:
   ```bash
   kubectl -n apps get pvc phoenix-pvc qdrant-pvc
   kubectl -n apps get deploy phoenix qdrant openclaw hermes-agent
   ```
3. **Shared-filesystem headroom check:** Inspect `growth-os-storage` metrics in Prometheus (or `df -h /mnt/k8s-data`) and confirm backing filesystems stay below 70% utilization.
