# PROJECT_STATUS.md

Living document. Update whenever a task transitions state. Dates are ISO (YYYY-MM-DD).

**Last updated:** 2026-12-30
**Current phase:** Phase 0 — Foundation
**Current milestone:** M0.1 — Repo scaffolding and durable documentation
**Next gate:** Phase 2 architecture review (user approval required before Phase 5 implementation)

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
| P0-12 | `git init` + initial commit | ⏳ Pending user approval | user | Proposed, not executed. See closing question. |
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
| P1-01 | Product requirements document (PRD) | ⬜ Not started | Draft lives at `docs/product/prd.md` once Phase 1 begins. |
| P1-02 | Software requirements specification (SRS) | ⬜ Not started | |
| P1-03 | User personas and journeys | ⬜ Not started | Four personas: student, individual dev, professional engineer, team admin. |
| P1-04 | Literature review | ⬜ Not started | Verified citations only. See `research/literature-review/README.md`. |
| P1-05 | Competitive analysis | ⬜ Not started | Sentry/Seer, SonarQube, Copilot, GitHub autofix, Datadog, mabl, Semgrep, OpenTelemetry. |
| P1-06 | Research questions + hypotheses | ⬜ Not started | RQ1–RQ5 from master spec. |
| P1-07 | Benchmark shortlist | ⬜ Not started | SWE-bench, Defects4J, BugsInPy. |
| P1-08 | Evaluation plan | ⬜ Not started | |

---

## Phase 2 — Architecture (behind the review gate)

| ID | Task | Status | Notes |
| --- | --- | --- | --- |
| P2-01 | System context diagram (Mermaid) | ⬜ Not started | |
| P2-02 | Container diagram | ⬜ Not started | |
| P2-03 | Component diagrams per module | ⬜ Not started | |
| P2-04 | Database ER diagram + schema v0 | ⬜ Not started | |
| P2-05 | API contract (OpenAPI skeleton) | ⬜ Not started | |
| P2-06 | Sequence diagrams (7 core workflows) | ⬜ Not started | Onboarding, investigation, repair, change-impact, security, memory, release. |
| P2-07 | Permission + autonomy model | ⬜ Not started | L0–L5. |
| P2-08 | Security threat model | ⬜ Not started | STRIDE + prompt-injection. |
| P2-09 | Sandbox isolation ADR | ⬜ Not started | ADR-0005. |
| P2-10 | Architecture review package | ⬜ Not started | Presented to user; approval required. |

---

## Phases 3–8

See `MILESTONES.md`. Expanded as each earlier phase closes.

---

## Change log for this file
- 2026-12-30: Created. All Phase 0 tasks recorded.
