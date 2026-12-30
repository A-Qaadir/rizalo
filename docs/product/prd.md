# RIZALO — Product Requirements Document (PRD)

**Status:** Draft — Phase 1, M1.1
**Owner:** Product (project lead)
**Date:** 2026-12-30
**Supersedes:** none
**Authoritative source:** `docs/product/master-spec.md`

> This PRD states *what* RIZALO must do and *why*, for the people who will build it and the people who will use it. It does not specify *how*. The SRS (`docs/product/srs.md`) formalises the functional and non-functional requirements; the architecture docs (`docs/architecture/`) choose the implementation.

---

## 1. Problem statement

Modern software teams carry a mounting cost that no existing tool fully absorbs:

1. **Understanding unfamiliar repositories** — new hires, consultants, and AI assistants waste hours reconstructing architecture that already exists in the heads of two or three engineers.
2. **Investigating failures** — a production incident today pulls evidence from logs, traces, metrics, recent commits, and stack traces, each tool with its own UI and its own sense of time. Correlation is manual.
3. **Writing and maintaining tests** — teams generate tests reactively, under deadline pressure, and lose coverage silently as code churns.
4. **Repairing defects with AI** — current AI coding tools *suggest* fixes. They do not *verify* them. "LGTM-looking" patches regress production.
5. **Managing software risk** — risk is mostly folklore (that module is scary, this engineer wrote that). It is rarely explainable, rarely measured, and almost never linked to evidence.

RIZALO's bet is that if a platform can combine **static repository intelligence**, **runtime evidence**, **sandboxed execution**, and **independent verification** under one honest UI, it can reduce the time to understand, investigate, and safely change software — without asking engineers to trust an opaque model.

## 2. Vision

**RIZALO is an intelligent software engineering platform that understands repositories, monitors runtime behaviour, investigates failures, generates tests, proposes repairs, and independently verifies those repairs in isolated environments — showing its evidence at every step and keeping humans in control of consequential actions.**

The product is credible because of its *honesty*, not just its intelligence: it tells the user what it checked, what it did not check, and what it does not yet know.

## 3. Goals and non-goals

### 3.1 Goals
- **G1.** Make an unfamiliar repository legible within minutes.
- **G2.** Correlate runtime failures with source revisions and tests.
- **G3.** Generate and execute tests tied to real code, not placeholder templates.
- **G4.** Produce **sandbox-verified** repair candidates with a visible diff, reproducible commands, and an independent verification report.
- **G5.** Explain software risk with heuristics first, measurements always, and ML only where it beats the heuristic.
- **G6.** Keep every consequential action (merge, deploy, rollback, production credential use) behind explicit human approval.
- **G7.** Be reproducible for research: benchmark adapters, seeds, container digests, and recorded runs.

### 3.2 Non-goals (explicit)
- **NG1.** Not a general-purpose IDE.
- **NG2.** Not a code host or Git replacement.
- **NG3.** Not a full observability platform; integrates with OpenTelemetry-compatible sources, does not replace Datadog/Grafana.
- **NG4.** Not a CI runner; integrates with GitHub Actions.
- **NG5.** Not a chat-only AI assistant.
- **NG6.** No autonomous production merges or deploys at any phase.
- **NG7.** No claim of a physical digital twin — the "software health digital twin" is a model of software, not of hardware.

## 4. Users and jobs-to-be-done

Full personas live in `docs/product/personas.md`. Short form here.

| Persona | Primary job | Secondary job |
| --- | --- | --- |
| **Student / beginner** | Understand what a repo *is* and how a failure *happens*. | Learn testing and debugging with real code. |
| **Individual developer** | Find bugs and generate tests on their own projects. | Review AI-proposed patches with evidence. |
| **Professional engineer** | Investigate production problems and safely change risky code. | Verify patches before shipping. |
| **Team / organization admin** | Manage permissions, integrations, autonomy policy, and audit. | Monitor engineering quality trends. |

## 5. Product principles

1. **Evidence before assertion.** The UI shows what RIZALO checked, from which source, at which revision.
2. **Sandbox before suggestion.** No repair appears to the user until it has been applied and tested in isolation.
3. **Humans hold the keys.** L5 actions are approvals, not defaults.
4. **Deterministic tools do the work; models explain it.** AST, test runners, scanners, and queries are the ground truth. The model summarises and reasons; it does not invent facts.
5. **Tenant isolation is not a feature — it is the product.** Any cross-tenant leak is a P0 release blocker.
6. **No fake data.** If a feature is not implemented, the UI does not simulate it. Demo data is labelled as demo.
7. **Research honesty.** Every citation verified, every benchmark number traceable to a recorded run.

## 6. Operating experiences

### 6.1 Learning Mode (students, beginners, onboarding)
- Explain a repository's structure, architecture, and modules.
- Explain errors and stack traces in accessible language.
- Walk through why a test fails and what a proposed patch does.
- All explanations are grounded in the *actual* repository, not generic answers.

### 6.2 Engineering Mode (daily professional use)
- Source references, repo/revision context.
- Logs, traces, stack traces, test runs, coverage, security findings.
- Dependency information, root-cause hypotheses, candidate diffs.
- Verification reports, risk scores, CI/CD status.
- Permission-aware controls; audit history visible.

## 7. Core product capabilities

Each capability maps to a module (`docs/product/modules/*`, Phase 1 continuation) and has acceptance criteria formalised in the SRS.

| # | Capability | Module(s) |
| --- | --- | --- |
| C1 | Register a repository (GitHub read-only or local) and scan it | A |
| C2 | Project Brain: structure, symbols, dependencies, architecture explanation | A |
| C3 | Software Intelligence Graph: real extracted entities, interactive | B |
| C4 | Test discovery, execution, generation, coverage, change-impact selection | C |
| C5 | Runtime intelligence via OpenTelemetry-compatible ingestion | D |
| C6 | Failure investigation with ranked hypotheses and evidence | E |
| C7 | Autonomous repair generation in sandboxed worktrees | F |
| C8 | Independent verification (separate logical pipeline from F) | G |
| C9 | Security findings from Semgrep + dependency + secret + config scans | H |
| C10 | Explainable risk analysis | I |
| C11 | Project-scoped engineering memory with search | J |
| C12 | Release Guardian integrated with GitHub Actions | K |
| C13 | Repository-aware developer copilot | L |

## 8. Signature experiences

1. **Software Health Digital Twin** — one navigable model of the software system (architecture, modules, tests, incidents, risks, releases).
2. **Failure Replay Laboratory** — reproduce failures from recorded inputs when they exist; be explicit when they don't.
3. **Autonomous Repair Arena** — multiple candidate patches compete under the same verification bar.
4. **Software Risk Radar** — visualise components by measured risk factors; click to see the evidence.
5. **Engineering Memory** — search past incidents, repairs, and decisions.

## 9. Autonomy and permissions

Formalised in `docs/security/autonomy-policy.md` (Phase 2). Short form:

- L0 Observe → L1 Analyse → L2 Generate → L3 Verify → L4 Propose → L5 Production.
- Default stance: read-only on user code; no automatic push/merge/deploy; no shell execution on host; no network in untrusted sandboxes; no secret access without scope.
- RBAC roles: Owner, Admin, Developer, Reviewer, Viewer. Backend-enforced.

## 10. Deployment modes

1. Local development (Docker Compose).
2. Self-hosted single-node.
3. Cloud-hosted control plane.
4. Hybrid: cloud control plane + local execution agent.

Trade-offs documented in `docs/deployment/` (Phase 4).

## 11. Success metrics

Measured on real projects during Phase 7 experiments; targets are **research hypotheses**, not marketing claims.

### 11.1 Product metrics (operational)
- **M-P1** Time-to-first-insight: user registers a repo → receives a meaningful structural overview. *Target: median < 5 minutes on a 50k-LOC repo on reference hardware.*
- **M-P2** Investigation turnaround: failure imported → top-3 hypotheses with evidence. *Target: median < 10 minutes.*
- **M-P3** Sandboxed repair latency: approved plan → verification report. *Target: median < 20 minutes for the SWE-bench Lite subset on reference hardware.*
- **M-P4** Human approval friction: L4/L5 steps take ≤ 2 clicks per action.

### 11.2 Research metrics
Defined against baselines in RQ1–RQ5. See `research/research-questions/`.

### 11.3 Trust metrics
- **M-T1** Zero cross-tenant leaks in the Phase 8 isolation test suite.
- **M-T2** 100 % of repair patches that reach the UI carry a verification report (even if that report says "inconclusive").
- **M-T3** 0 fabricated citations in `research/` at every review.
- **M-T4** 0 "working-looking" UI controls that don't do what they say.

## 12. Dependencies and constraints

### 12.1 External dependencies
- GitHub (read-only repo access via GitHub App).
- GitHub Actions (CI integration).
- OpenTelemetry-compatible telemetry sources (optional).
- AI provider (Anthropic primary; adapter is provider-neutral).
- Semgrep, dependency scanners, Tree-sitter grammars.

### 12.2 Constraints
- Docker not currently on the development machine — sandbox mechanism decided in ADR-0005 (Phase 2).
- No cloud environment provisioned yet; Phase 4 ships Docker Compose first.
- Single-engineer project at Phase 0: scope aggressively per phase.

## 13. Risks

| # | Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | Sandbox escape from untrusted repo code | Medium | Critical | ADR-0005 isolation; no host Docker socket mount; Phase 8 escape tests. |
| R2 | Prompt injection via repo content | High | High | Repo = data, not instructions; tool-use allowlist; structured outputs. |
| R3 | Cross-tenant leak via permission bug | Medium | Critical | Backend-enforced RBAC; tenant isolation test suite (M8.2). |
| R4 | Model provider outage breaks product | Medium | High | Deterministic tools keep working; adapter degrades gracefully. |
| R5 | Research findings don't support the pitch | Medium | Medium | Honest reporting; non-results are findings too. |
| R6 | Scope creep beyond a solo-engineer timeline | High | Medium | Strict phase gates; clear non-goals; vertical-slice first (M5). |
| R7 | Dataset contamination on SWE-bench with modern LLMs | High | High | Use SWE-bench Verified subsets with care; document leakage risk per experiment. |
| R8 | GitHub API rate limits on larger projects | Medium | Medium | Caching layer; incremental scans; use a GitHub App with higher limits. |

## 14. Phased release plan (headline)

Full plan in `MILESTONES.md`.

- **Phase 0** ✅ Foundation.
- **Phase 1** (current) Research + specifications.
- **Phase 2** Architecture + DB schema + API + threat model. **Review gate before Phase 5.**
- **Phase 3** Design system + frontend foundation.
- **Phase 4** Backend foundation.
- **Phase 5** First end-to-end vertical slice (headline demo).
- **Phase 6** Advanced intelligence.
- **Phase 7** Research experiments.
- **Phase 8** Hardening and public release prep.

## 15. Open questions (for the review gate)

- **OQ1** Sandbox: Docker rootless vs. gVisor vs. Firecracker vs. Podman — decided in ADR-0005.
- **OQ2** Graph store: PostgreSQL + indexes vs. a dedicated graph DB — threshold criteria for switching?
- **OQ3** Memory retrieval: PG full-text first; when does pgvector become justified by measurement?
- **OQ4** Local execution agent protocol: WebSocket + mTLS vs. GRPC vs. HTTPS long-poll — decided in ADR.
- **OQ5** Licensing: Apache-2.0 vs. AGPL-3.0 — decided before public release.
