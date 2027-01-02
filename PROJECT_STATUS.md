# PROJECT_STATUS.md

Living document. Update whenever a task transitions state. Dates are ISO (YYYY-MM-DD).

**Last updated:** 2027-01-02
**Current phase:** Phase 11 — Intelligence loop — **COMPLETE**
**Current milestone:** **RIZALO v0.3.0 tagged and released.** 323 tests passing against real Postgres + Redis, 0 security-sweep findings, 0 pip-audit findings, 0 k8s-lint findings, all six CI jobs green on every push, cosign-signed + SLSA-attested images at `ghcr.io/A-Qaadir/rizalo/backend:0.3.0`. The clone-run-investigate loop is closed end-to-end for the first time.
**Next gate:** Phase 12 scoping. Investigator needs to start consuming Project Brain's symbol table; Security Intelligence (Semgrep, dep scanning per repo); Release Guardian UI; and the sandbox-with-deps story for repos whose tests have non-stdlib imports.

## v0.3.0 at a glance

| | |
|---|---|
| Phases completed | 0 → 11 |
| Merged PRs (Phase 10 + 11) | 8 (#35, #36, #38, #39, #40, #41, #42, #43) |
| Backend tests | 323 passing, 2 skipped, real services |
| Security sweep findings | 0 |
| pip-audit CVE findings | 0 |
| ADRs | 13 (indexed in `docs/architecture-decisions/README.md`) |
| CI jobs | lint, security-sweep, pip-audit, k8s-lint, backend-tests, docker-build — all green |
| Release surface | `ghcr.io/A-Qaadir/rizalo/backend:<version>` on `v*` tag push, cosign-signed + SLSA-attested |

See [`CHANGELOG.md`](CHANGELOG.md) for the full v0.3.0 release notes.

## What the loop actually does now (v0.3.0)

1. Register a public Python repo via the UI
2. Click **Scan** (Project Brain) → see its extracted symbols, grouped by kind
3. Paste a commit SHA, click **Run tests** → RIZALO clones it, runs pytest in the rootless Docker sandbox, parses results
4. Every failing test auto-creates an Investigation with ranked hypotheses + evidence
5. Click an investigation → see the failing test, hypotheses, evidence
6. Click **Generate (heuristic | AI)** → see a scaffold regression-test proposal (AI uses your own Anthropic key, budget-capped)

Every button is a real API call. No demo paths. No mocks along the happy path.

## Known limitations still outstanding (transparent list)

- **Investigator doesn't consume Project Brain symbols yet.** Brain extracts them; the investigator still reads source slices directly. Connecting the two is the next obvious win (Phase 12).
- **Sandbox has `--network=none`.** Tests must import only the repo's own code + stdlib. Repos with dependencies need a custom runner image with baked deps — a future phase.
- **Sync test runs, not queued.** 2/min rate limit, 180s default walltime. Async queue lands when a real operator hits the limit.
- **JS / TS test runner in the pipeline.** Pytest first; vitest/jest with its own runner image is a future phase.
- **Release Guardian UI.** Backend guardian exists; no UI for browsing decisions. Next phase.
- **Engineering Memory search UI.** Backend FTS + embeddings trigger exist; no UI. Next phase.
- **OIDC / SSO implementation.** [ADR-0013](docs/architecture-decisions/ADR-0013-oidc-adapter-design.md) locks the design; implementation is gated on the integration-test IdP choice (Google Workspace / Okta / Entra ID / Authentik).
- **Vector search.** Measured baseline + adoption trigger live ([ADR-0008](docs/architecture-decisions/ADR-0008-memory-retrieval-fts-vs-vector.md)); pgvector adoption stays data-driven.
- **Helm chart, Ingress, HPA, NetworkPolicy in-tree.** Deliberately out of `infrastructure/k8s/base/` — operator-layer concerns ([explained](infrastructure/k8s/README.md)).
- **`--forwarded-allow-ips '*'` operator responsibility.** Unchanged from v0.1.0 — deployment assumes a reverse proxy in front of port 8000.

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
