---
title: Use one private archive for n8n backups on the volume scanned by the storage exporter
author: Quinn
date: 2026-12-02
branch: main
id: l-ce6765ac
scope: repo
status: active
src: agent
touches:
  - ".github/copilot-instructions.md"
  - AGENTS.md
  - apps/base/n8n/n8n-deployment.yaml
  - clusters/my-homelab/flux-system/gotk-components.yaml
  - apps/base/growth-os-storage/manifests.yaml
---

## Decided
Use SQLite's online backup API, verify database integrity, and package the backup into a single mode-0600 archive when keeping it on the n8n PVC. Verify the database and configuration checksums inside the archive before deleting the staging directory.
## Tried and ruled out
A private mode-0700 directory at the root of the n8n volume made the storage exporter respond with HTTP 503 for the entire worker measurement. A private regular file lets the exporter stat its allocated blocks without opening the contents. All 25 Prometheus targets came back after replacing the directory with the verified archive.
## Watch out
In the code: apps/base/growth-os-storage/manifests.yaml walks directories with os.scandir and returns 503 on any OSError. Preserve that integrity check and the exporter's restricted privileges. Leave backup files and any n8n encryption configuration mode 0600.
