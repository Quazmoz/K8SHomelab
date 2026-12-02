---
title: Use an explicit cache pull policy for the digest-pinned n8n image
author: Quinn
date: 2026-12-02
branch: main
id: l-f4ed39d2
scope: repo
status: active
src: agent
touches:
  - ".github/copilot-instructions.md"
  - AGENTS.md
  - apps/base/openwebui/openwebui-deployment.yaml
  - apps/base/n8n/n8n-deployment.yaml
---

## Decided
Use IfNotPresent on the explicitly digest-pinned n8n deployment. The worker already held the exact target image after a read-only image volume reported a successful pull. The replacement then launched from that verified cached digest.
## Tried and ruled out
Staging alone did not avoid an outage. The old pull policy persisted on the live Deployment as Always, so the new Recreate pod queued another registry request behind other images while the old serving pod was already stopped.
## Watch out
In the code: apps/base/n8n/n8n-deployment.yaml sets both the digest and pull policy explicitly. Preserve Recreate for the SQLite writer. If a pending replacement blocks Recreate while terminating, verify that no container ever started and its replica set is scaled to zero before removing it. Verify the ingress health endpoint and compare saved workflows, encrypted credential rows and users against the SQLite backup after startup.
