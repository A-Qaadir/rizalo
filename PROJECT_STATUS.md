# PROJECT_STATUS.md

Living document. Update whenever a task transitions state. Dates are ISO (YYYY-MM-DD).

**Last updated:** 2026-12-31
**Current phase:** Phase 8 — Hardening and release — **COMPLETE**
**Current milestone:** **RIZALO v0.1.0 tagged and released.** 202 tests passing, 0 security sweep findings, CI gating every push, published container image at `ghcr.io/A-Qaadir/rizalo/backend:0.1.0`.
**Next gate:** Phase 9 planning — frontend wire-up, dependency CVE scanning in CI, image signing, k8s manifests, OIDC. See the planning gaps below before scoping.

## v0.1.0 at a glance

| | |
|---|---|
| Phases completed | 0 → 8c |
| Merged PRs (Phase 7–8) | 9 (#17 → #25) |
| Backend tests | 202 passing, 2 skipped |
| Security sweep findings | 0 |
| ADRs | 12 (indexed in `docs/architecture-decisions/README.md`) |
| CI jobs | lint, security-sweep, backend-tests (real Postgres+Redis), docker-build |
| Release surface | `ghcr.io/A-Qaadir/rizalo/backend:<version>` on `v*` tag push |

See [`CHANGELOG.md`](CHANGELOG.md) for the full 0.1.0 release notes.

## Phase 9 scoping gaps (NOT in 0.1.0)

Explicitly deferred so 0.1.0 shipped honest:

- **Frontend wire-up.** Scaffold exists; nothing is connected to the API yet.
- **OIDC / SSO.** Bearer tokens are tenant-scoped, not user-scoped.
- **Token expiry.** Revocation is the only control; tokens are immortal otherwise.
- **`pip-audit` in CI.** Manual runs only.
- **Image signing (cosign) + image digest pinning** in Dockerfile FROM lines.
- **k8s manifests.** Compose is the Phase 8 reference target.
- **Vector search.** Measured baseline + trigger live ([ADR-0008](docs/architecture-decisions/ADR-0008-memory-retrieval-fts-vs-vector.md)); adoption is data-driven.

---

## Phase 0 — Foundation

| ID | Task | Status | Owner | Notes |
| --- | --- | --- | --- | --- |
| P0-01 | Environment inspection | ✅ Done | assistant | Git, Python 3.12, Node, npm available on Windows 11. Docker not on PATH — flagged for Phase 4. |
| P0-02 | Target folder chosen | ✅ Done | user | `C:\Data\Abu\Desktop\SOLO_1` |
| P0-03 | `CLAUDE.md` authored | ✅ Done | assistant | Durable instructions. |
| P0-04 | `PROJECT_STATUS.md` created | ✅ Done | assistant | This file. |
| P0-05 | `MILESTONES.md` created | ✅ Done | assistant | Roadmap through Phase 8. |
| P0-06 | `README.md` stub | ✅ Done | assistant | Public-facing intro + status badge. |
| P0-07 | `LICENSE`, `.gitignore`, `.env.example`, `SECURITY.md`, `CONTRIBUTING.md` | ✅ Done | assistant | Baseline open-source hygiene. |
| P0-08 | Monorepo folder skeleton | ✅ Done | assistant | frontend/, backend/, local-agent/, workers/, shared/, infrastructure/, research/, docs/, scripts/, tests/. |
| P0-09 | `docs/` index + section READMEs | ✅ Done | assistant | Product, architecture, API, security, workflows, design, deployment, database. |
| P0-10 | `research/` index + section READMEs | ✅ Done | assistant | Literature review, competitive analysis, RQ, experiments, datasets, results. |
| P0-11 | ADR-0001 recorded | ✅ Done | assistant | Initial stack choice: Next.js + FastAPI + PostgreSQL + Anthropic adapter. |
| P0-12 | `git init` + initial commit | ✅ Done | user approved | Branch `main`, commit `c28875f`. Identity set via env vars for this commit (global git config not modified). |
| P0-13 | Master spec archived | ✅ Done | assistant | Stored verbatim at `docs/product/master-spec.md`. |

### Known gaps / explicit limitations at end of Phase 0
- **No code has been written.** This is deliberate per the spec's Phase 0 → architecture-review gate.
- **No GitHub remote.** Local-only until user configures one.
- **No Docker on PATH.** Phase 4 sandbox design must either require install or default to an alternative isolation mechanism (gVisor / Firecracker / WSL namespace). Decision deferred to ADR-0005.
- **No model API keys configured.** `.env.example` lists variables; nothing is wired.

---

## Phase 1 — Research and specification

| ID | Task | Status | Notes |
| --- | --- | --- | --- |
| P1-01 | Product requirements document (PRD) | ✅ Done | `docs/product/prd.md`. 15 sections, open questions carried forward to architecture review. |
| P1-02 | Software requirements specification (SRS) | ✅ Done | `docs/product/srs.md`. FR/NFR with acceptance criteria, traceability to capabilities C1–C13. |
| P1-03 | User personas (journeys later) | ✅ Done | `docs/product/personas.md`. P1 student, P2 individual dev, P3 professional engineer, P4 admin. Detailed journeys deferred. |
| P1-04 | Literature review | ⬜ Not started | **Next session.** Minimum 25 verified sources. |
| P1-05 | Competitive analysis | ⬜ Not started | After literature. 8+ products, vendor-sourced claims. |
| P1-06 | Research questions + hypotheses | ✅ Done (skeletons) | `research/research-questions/RQ1..RQ5.md`. Hypotheses, variables, baselines, procedures, threats. Literature anchoring in M1.4. |
| P1-07 | Benchmark shortlist | ⬜ Not started | SWE-bench Verified, Defects4J, BugsInPy — detailed evaluation after literature review. |
| P1-08 | Evaluation plan | ⬜ Not started | Composed from RQ files once baselines + datasets are fixed. |

---

## Phase 2 — Architecture (behind the review gate)

| ID | Task | Status | Notes |
| --- | --- | --- | --- |
| P2-01 | System context diagram (Mermaid) | ✅ Done | `docs/architecture/c4-context.md`. |
| P2-02 | Container diagram | ✅ Done | `docs/architecture/c4-container.md`. |
| P2-03 | Component diagrams per module A–L | ✅ Done | `docs/architecture/c4-components.md`. |
| P2-04 | Database ER diagram + schema v0 + tenancy + migrations + retention | ✅ Done | `docs/database/*`. |
| P2-05 | API contract (OpenAPI 3.1 skeleton + conventions) | ✅ Done | `docs/api/openapi.yaml`, `docs/api/conventions.md`. |
| P2-06 | Sequence diagrams (7 core workflows) | ✅ Done | `docs/workflows/1..7-*.md`. |
| P2-07 | Permission + autonomy model | ✅ Done | `docs/security/autonomy-policy.md`. |
| P2-08 | Security threat model + prompt-injection + sandbox-design | ✅ Done | `docs/security/threat-model.md`, `prompt-injection.md`, `sandbox-design.md`. |
| P2-09 | Sandbox mechanism ADR + graph-store + memory + local-agent + licensing ADRs | ✅ Done | ADR-0002..0006. |
| P2-10 | Architecture review package | ✅ Assembled; **awaiting user approval** | `docs/architecture/review-package.md` is the single entry point. |

---

## Phases 3–8

See `MILESTONES.md`. Expanded as each earlier phase closes.

---

## Change log for this file
- 2026-12-30: Created. All Phase 0 tasks recorded.
