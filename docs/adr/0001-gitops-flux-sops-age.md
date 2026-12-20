# ADR-0001: Declarative GitOps with Flux CD and SOPS/Age Secrets

- **Status:** `Accepted`
- **Date:** 2026-12-20
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `clusters/my-homelab/flux-system/gotk-sync.yaml`, `clusters/my-homelab/apps.yaml`, `apps/base/kustomization.yaml`, `.sops.yaml`, `docs/SECURITY.md`

---

## Context & Problem Statement

Running 15+ stateful, networking, and AI workloads across two bare-metal nodes via manual `kubectl apply` and ad-hoc secret creation creates configuration drift, unrecoverable cluster rebuilds, and accidental credential leaks in Git. At the same time, this homelab is hosted in a public GitHub repository (`Quazmoz/K8SHomelab`), runs on a slow home uplink, and has tight RAM constraints—so the GitOps engine itself must stay lightweight and keep secrets encrypted at rest in Git without requiring an external cloud KMS.

## Decision Drivers

- **Security:** Zero plaintext secrets committed to Git; decryption keys isolated to the operator's workstation and a single `flux-system/sops-age` cluster secret.
- **Blast Radius:** Prevent manual snowflake drift and guarantee that deleting a broken node or rebuilding a service converges back to Git state.
- **GitOps Compatibility:** Pull-based reconciliation for both raw Kustomize manifests and Helm charts (`helm.toolkit.fluxcd.io/v2`) from one repository layout.
- **Homelab RAM/CPU Limits:** Low control-plane overhead (no heavy Java/UI-first CD stack); no separate secret-manager cluster (e.g., Vault HA) eating scarce RAM.
- **Cost & Licensing:** 100% OSS, zero cloud KMS or SaaS dependencies.

## Considered Options

- **Option 1: Flux CD v2 + SOPS/Age (Chosen)**
  - *Pros:* Pull-based reconciliation with native `decryption.provider: sops` in `Kustomization`; lightweight Go controllers; encrypts only `data`/`stringData` values so Git diffs remain readable; zero external KMS dependency.
  - *Cons:* No built-in web UI; `prune: true` will delete PVCs if a workload is removed from `apps/base/kustomization.yaml` instead of scaled to zero; remote Kustomize URLs break the entire `apps` build during GitHub raw outages; mutating an immutable `Job` template blocks the entire `apps` dry-run.
- **Option 2: Argo CD + External Secrets Operator (ESO) / Vault**
  - *Pros:* Rich web UI, strong multi-cluster visualization, dynamic secret rotation via Vault/cloud KMS.
  - *Cons:* Higher baseline RAM footprint (Argo API/UI/repo-server/Redis + Vault or cloud KMS); SOPS decryption requires a custom Config Management Plugin (CMP) sidecar instead of native first-class support.
- **Option 3: CI Push (`kubectl apply` / Jenkins / GitHub Actions) + Sealed Secrets**
  - *Pros:* Familiar push workflow; cluster-bound public-key encryption.
  - *Cons:* Exposes cluster API credentials to CI runners; no continuous drift detection; Sealed Secrets cannot be decrypted or audited locally during code review without cluster access.

## Decision Outcome

**Chosen option:** **Flux CD v2 + SOPS/Age**

`clusters/my-homelab/flux-system/gotk-sync.yaml` polls `ssh://git@github.com/Quazmoz/K8SHomelab` (`main`) every 1 minute and reconciles `clusters/my-homelab` every 10 minutes. `clusters/my-homelab/apps.yaml` reconciles `./apps/base` with `prune: true` and `decryption.provider: sops` using the in-cluster `flux-system/sops-age` key. `.sops.yaml` enforces Age encryption of `^(data|stringData)$` for any file matching `.*\.(secret|creds|enc)\.yaml` or under `secrets/`.

Operational guardrails established from production incidents in this repo:
- **Vendor upstream raw manifests in Git** (e.g., `apps/base/metallb-system/metallb-native.yaml`) rather than referencing remote GitHub raw URLs that fail `kustomize` builds during upstream outages.
- **Pause workloads via root `replicas: count: 0`** in `apps/base/kustomization.yaml` (never comment out stateful directories) so Flux `prune: true` preserves PVCs and data.
- **Upgrade 1–2 images per push** (pre-pulling >1 GiB images like Paperclip on the target node) to avoid serialized kubelet pull stalls on the slow uplink, and rename Jobs instead of mutating existing Job specs.

*(Note: Infrastructure components—MetalLB, Traefik ingress, local-storage, metrics-server, sysbox—currently live inside `apps/base/` under this single `apps` Kustomization rather than a separate `infrastructure/` tree. Splitting infrastructure into an ordered parent Kustomization with `dependsOn` is a future option if boot-order dependencies grow.)*

## Security & Operational Consequences

- **Positive:** Every deployed manifest and encrypted secret is versioned, auditable, and reproducible from Git; cluster pulls changes without exposing `:6443` to external CI.
- **Negative:** Single-Kustomization coupling—a single invalid manifest or immutable `Job` diff in `apps/base/` stalls reconciliation for all apps until fixed. Rotating the Age private key requires re-encrypting every `*.enc.yaml` file and updating `flux-system/sops-age`.
- **Blast-Radius Impact:** Compromise of the Age private key exposes all encrypted secrets in Git history. Compromise of the `flux-system` namespace grants cluster-admin deployment rights—reinforcing the need for strict RBAC (ADR-0006) and network isolation (ADR-0005).

## Verification / Failure Test

1. **GitOps convergence check:** Confirm both `flux-system` and `apps` Kustomizations report `Ready=True` at the latest `main` commit:
   ```bash
   kubectl -n flux-system get gitrepositories,kustomizations
   ```
2. **SOPS plaintext leak check (negative test):** Verify every secret file matching `.sops.yaml` contains a `sops:` metadata block and encrypted `ENC[AES256_GCM,...]` values before pushing:
   ```bash
   find apps/ -regextype posix-extended -regex '.*\.(secret|creds|enc)\.yaml' -exec grep -L '^sops:' {} +
   # Expected: empty output (zero unencrypted secret manifests)
   ```
3. **Prune-safety check:** Confirm paused stateful apps (`phoenix`, `qdrant`, `openclaw`, `hermes-agent`) remain listed under `resources:` in `apps/base/kustomization.yaml` with `replicas: count: 0` so their PVCs survive reconciliation.
