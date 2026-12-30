# ADR-0006 — Licensing

- **Status:** Proposed (Phase 2). Decision deferred to a dedicated review before the Phase 8 public release.
- **Date:** 2026-12-30

## Context

RIZALO has not chosen an open-source licence. The master spec notes a TBD. The decision affects contribution dynamics, enterprise adoption, and alignment with the research mission.

## Options

| Option | Fit | Notes |
| --- | --- | --- |
| **Apache-2.0** | Permissive, enterprise-friendly, explicit patent grant. Matches the research mission of broad reproducibility. | Likely choice. |
| **MIT** | Simpler, permissive. No patent grant. | Less protective than Apache. |
| **AGPL-3.0** | Reciprocal; network-use clause may protect against proprietary forks offering RIZALO as a service without contributing back. | High friction for enterprise adoption. |
| **BUSL / SSPL** | Non-OSI "open-but-protected". | Rejected for a research platform. |

## Decision

Deferred. The licence will be chosen in a dedicated review before the first public release (Phase 8). Until then, the repo remains private under `LICENSE` TBD language.

## Consequences

- Public contributors are blocked until the licence is in place.
- Any third-party research use before Phase 8 requires explicit written permission.

## Reversibility

Changing a licence after the first public release is painful (needs existing contributors' agreement). Choose carefully, once.
