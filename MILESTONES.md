# MILESTONES.md

Roadmap for RIZALO. Each milestone has an exit criterion. No milestone is "done" until its exit criterion is demonstrably met.

Legend: ✅ done · 🟡 in progress · ⬜ not started · ⛔ blocked

---

## Phase 0 — Foundation 🟡

**Exit criterion:** All durable docs exist, repo skeleton is in place, and the user has approved moving to Phase 1.

- M0.1 — Repo scaffolding and documentation ✅
- M0.2 — Initial commit under version control ⬜ (pending user approval)

## Phase 1 — Research and specification ⬜

**Exit criterion:** PRD + SRS + literature review + competitive analysis + RQs + evaluation plan reviewed by the user.

- M1.1 — Product requirements document
- M1.2 — Software requirements specification
- M1.3 — Personas and journeys
- M1.4 — Verified literature review (minimum 25 papers, DOIs checked)
- M1.5 — Competitive analysis (8+ products, sources cited)
- M1.6 — RQ1–RQ5 operationalised with hypotheses and metrics
- M1.7 — Benchmark/dataset shortlist
- M1.8 — Evaluation plan

## Phase 2 — Architecture ⬜

**Exit criterion:** Architecture review package reviewed and approved by the user. **This is the gate before any Phase 5 code.**

- M2.1 — C4 diagrams (context, container, component)
- M2.2 — Database schema v0 + ER diagram
- M2.3 — API contract (OpenAPI v3) skeleton
- M2.4 — Workflow sequence diagrams (×7)
- M2.5 — Autonomy & permission model
- M2.6 — Security threat model (STRIDE + prompt-injection + multi-tenant isolation)
- M2.7 — Sandbox isolation decision (ADR)
- M2.8 — AI adapter contract
- M2.9 — Architecture review package and sign-off

## Phase 3 — Design system and frontend foundation ⬜

**Exit criterion:** A navigable Next.js shell with the design system, auth screens, and workspace/project shell — zero fabricated data, all states handled.

- M3.1 — Brand (wordmark, logo concept, tokens, typography, palette)
- M3.2 — Component library stubs
- M3.3 — App shell + navigation + routing
- M3.4 — Auth screens (UI only; wiring in Phase 4)
- M3.5 — Workspace / project shells with empty + error + loading states

## Phase 4 — Backend foundation ⬜

**Exit criterion:** FastAPI service with PostgreSQL migrations, auth, RBAC, project registration, job queue, audit log, Docker Compose, CI green.

- M4.1 — FastAPI + Alembic + PostgreSQL + Redis in Docker Compose
- M4.2 — Auth (email + OAuth placeholder) + sessions/tokens
- M4.3 — RBAC (owner/admin/dev/reviewer/viewer), enforced server-side
- M4.4 — Organizations / workspaces / projects / repositories CRUD
- M4.5 — Job lifecycle service (queued/running/completed/failed/cancelled/timed-out)
- M4.6 — Audit log service
- M4.7 — CI (lint, type-check, pytest)

## Phase 5 — First end-to-end vertical slice ⬜

**Exit criterion:** A user can register a repo and walk the full chain end to end on a real repository, with evidence shown at every step.

1. Create workspace
2. Register repo (local or GitHub read-only)
3. Scan repo (Tree-sitter + language detection)
4. Extract code intelligence (symbols, imports, dependencies)
5. Build the software intelligence graph (PG-backed, not fake nodes)
6. Discover tests
7. Execute tests in sandbox
8. Run one security scanner (Semgrep + dependency audit)
9. Open an investigation from a failing test
10. Generate a candidate repair in a disposable Git worktree
11. Independently verify the candidate
12. Present evidence; require human approval to open a PR
13. Record the outcome in engineering memory

## Phase 6 — Advanced intelligence ⬜

- M6.1 — Runtime intelligence (OpenTelemetry ingestion)
- M6.2 — Investigation improvements (hypothesis ranking, evidence correlation)
- M6.3 — Change-impact analysis + test selection
- M6.4 — Risk Radar with explainable heuristics (ML only when justified)
- M6.5 — Repair Arena (multi-candidate comparison)
- M6.6 — Engineering Memory retrieval (pgvector when measured useful)
- M6.7 — Release Guardian + GitHub Actions integration

## Phase 7 — Research experiments ⬜

- M7.1 — Benchmark runners (SWE-bench / Defects4J / BugsInPy adapters)
- M7.2 — Baseline comparison harness
- M7.3 — Metrics collection + reporting
- M7.4 — Reproducibility pack (seed, env, commands, container image digest)

## Phase 8 — Hardening and release ⬜

- M8.1 — Security testing (sandbox escape attempts, prompt injection corpus)
- M8.2 — Tenant isolation test suite
- M8.3 — Integration, performance, reliability tests
- M8.4 — Documentation sweep
- M8.5 — Public GitHub repo preparation

---

## Non-goals (explicit)

To stay honest about scope:

- RIZALO is **not** a general IDE, not a code host, not a replacement for Git, not a replacement for a full observability platform, not a CI runner, and not a production-ready product at the end of Phase 5. Phase 5 is the first credible demo, nothing more.
- The "digital twin" is a software model; it does **not** claim hardware or physical-plant modelling.
- Autonomous production merges and deploys are out of scope at every phase. L5 requires explicit human action.
