# ADR-NNNN: Short Imperative Decision Title

- **Status:** `Proposed` | `Accepted` | `Superseded` | `Deprecated`
- **Date:** YYYY-MM-DD
- **Deciders:** Quinn Favo (Platform Owner)
- **Related Manifests/Paths:** `apps/base/...`, `clusters/my-homelab/...`

---

## Context & Problem Statement

State the concrete operational failure mode, security exposure, or homelab resource constraint forcing this decision. Cite exact cluster components, hardware limits, or past incidents—no abstract boilerplate.

## Decision Drivers

- **Security:** Threat model, credential handling, least privilege, and auditability.
- **Blast Radius:** What fails if this component is compromised, misconfigured, or unavailable.
- **GitOps Compatibility:** Declarative reconciliation under Flux CD (`prune: true`) without manual snowflake state.
- **Homelab RAM/CPU Limits:** Footprint on two bare-metal nodes (`orangepi6plus` ARM64 + `quinn-hpprobook430g6` x86_64) and slow-uplink image pull constraints.
- **Cost & Licensing:** Self-hosted OSS without paywalls on core security/auth/audit features.

## Considered Options

- **Option 1: `<Name>`**
  - *Pros:* Concrete technical advantage.
  - *Cons:* Concrete operational, resource, or security trade-off.
- **Option 2: `<Name>`**
  - *Pros:* Concrete technical advantage.
  - *Cons:* Concrete operational, resource, or security trade-off.
- **Option 3: `<Name>`**
  - *Pros:* Concrete technical advantage.
  - *Cons:* Concrete operational, resource, or security trade-off.

## Decision Outcome

**Chosen option:** **`<Option Name>`**

Explain why this option beats the alternatives against the Decision Drivers above. State any explicit scope boundaries or intentional shortcuts (and what trigger would force revisiting this decision).

## Security & Operational Consequences

- **Positive:** Measurable security, reliability, or operational gains.
- **Negative:** New operational burden, failure modes, or resource costs accepted by this choice.
- **Blast-Radius Impact:** Explicitly describe what breaks if this component goes down or is compromised, and what stays isolated.

## Verification / Failure Test

Concrete commands, audit checks, or chaos/negative tests run against the cluster to prove the decision works as designed:

```bash
# Example verification or negative test command
```
