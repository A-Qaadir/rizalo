# RIZALO — Software Requirements Specification (SRS)

**Status:** Draft — Phase 1, M1.2
**Owner:** Engineering (project lead)
**Date:** 2026-12-30
**Companion:** `docs/product/prd.md`

Requirements are tagged `FR-xxx` (functional) and `NFR-xxx` (non-functional). Priority: **MUST** (vertical-slice blocker), **SHOULD** (Phase 6+), **MAY** (post-Phase 8). Each requirement has an *acceptance test* phrased so a reviewer can tell when it is met.

Requirements trace back to capabilities `C1..C13` in the PRD.

---

## 1. Scope

This SRS covers Phase 2–5 implementation. Phase 6+ requirements are listed but may be refined when their phase begins.

## 2. Actors

| ID | Actor | Note |
| --- | --- | --- |
| A1 | End user (one of four personas) | Authenticated. |
| A2 | Organization Admin | Elevated role. |
| A3 | Local Execution Agent | Trusted, scoped, authenticated. |
| A4 | GitHub (external) | OAuth / GitHub App. |
| A5 | Model provider (external) | Via AI adapter. |
| A6 | Telemetry source (external) | OpenTelemetry-compatible. |

## 3. Functional requirements

### 3.1 Identity, organizations, workspaces, projects (→ C1, platform)

- **FR-ID-01 (MUST)** Users sign in with email + password; OAuth is optional for Phase 4.
  *Acceptance:* a new user can create an account, sign in, sign out, and receive a session token with a bounded lifetime.
- **FR-ID-02 (MUST)** Each user belongs to one or more organizations. The first org is created on sign-up.
- **FR-ID-03 (MUST)** An organization has workspaces; a workspace has projects.
- **FR-ID-04 (MUST)** RBAC roles: Owner, Admin, Developer, Reviewer, Viewer. Enforced in the backend, not only the UI.
  *Acceptance:* a Viewer attempting a Developer-only API call receives `403` regardless of frontend state.
- **FR-ID-05 (MUST)** All resources are tenant-scoped. Cross-tenant reads/writes return `404`.
  *Acceptance:* Phase 8 isolation test suite passes 100 %.
- **FR-ID-06 (SHOULD)** SSO (OIDC) for Phase 6.

### 3.2 Repository registration and scanning (→ C1)

- **FR-REPO-01 (MUST)** Register a GitHub repository via a scoped GitHub App installation (read-only by default).
- **FR-REPO-02 (MUST)** Register a local repository via the Local Execution Agent.
- **FR-REPO-03 (MUST)** Reject registration if the user lacks repo access or org permission.
- **FR-REPO-04 (MUST)** Track repository revisions (commit hash, branch, tag).
- **FR-REPO-05 (MUST)** Incremental re-scan on new commits; full scan on first register.
- **FR-REPO-06 (MUST)** Scan job records status (queued, running, completed, failed, cancelled, timed-out) and progress.

### 3.3 Project Brain — code understanding (→ C2)

- **FR-BRAIN-01 (MUST)** Detect languages and major frameworks.
- **FR-BRAIN-02 (MUST)** Parse source with Tree-sitter (or language-appropriate parser) and extract: files, directories, modules, classes, functions, methods, imports.
- **FR-BRAIN-03 (MUST)** Index symbols and intra-repo dependencies.
- **FR-BRAIN-04 (MUST)** Produce a structural overview with source references (file + line range).
  *Acceptance:* a user viewing the overview can click any statement and land on the referenced source lines at the scanned revision.
- **FR-BRAIN-05 (SHOULD)** Detect tests and test frameworks.
- **FR-BRAIN-06 (SHOULD)** Semantic code search.
- **FR-BRAIN-07 (MAY)** Cross-repo dependency awareness (Phase 7+).

### 3.4 Software Intelligence Graph (→ C3)

- **FR-GRAPH-01 (MUST)** Represent entities extracted by the Project Brain as nodes and edges stored in PostgreSQL.
- **FR-GRAPH-02 (MUST)** Interactive navigation, selection, search, filter, zoom, source navigation.
- **FR-GRAPH-03 (MUST)** Every node ties back to a real source artifact. No placeholder nodes.
- **FR-GRAPH-04 (SHOULD)** Impact analysis: given a changed file, show reachable symbols and tests.
- **FR-GRAPH-05 (MAY)** Switch to a graph DB when a documented query benchmark justifies it (ADR required).

### 3.5 Testing intelligence (→ C4)

- **FR-TEST-01 (MUST)** Discover test files per the detected framework (pytest, Jest, Vitest, Go test, etc.).
- **FR-TEST-02 (MUST)** Execute tests in a sandbox (ADR-0005 isolation) with CPU/memory/disk/timeout limits.
- **FR-TEST-03 (MUST)** Record per-run: duration, exit code, stdout/stderr, failed tests with stack traces, pass/fail counts.
- **FR-TEST-04 (MUST)** Compute line coverage; branch coverage when the framework supports it.
- **FR-TEST-05 (SHOULD)** Generate candidate unit tests via the AI adapter; generated tests are executed before being shown to the user.
- **FR-TEST-06 (SHOULD)** Change-impact-based test selection with an explanation ("selected because file X imports Y which Z tests cover").
- **FR-TEST-07 (SHOULD)** Flaky test detection across historical runs.
- **FR-TEST-08 (MAY)** Mutation testing.

### 3.6 Runtime intelligence (→ C5)

- **FR-RUN-01 (SHOULD)** Ingest OTLP traces, metrics, and logs.
- **FR-RUN-02 (SHOULD)** Normalise and correlate events across services.
- **FR-RUN-03 (SHOULD)** Link runtime events to source revisions.
- **FR-RUN-04 (SHOULD)** Never fabricate telemetry; absence of a source is reported as absence.

### 3.7 Investigation engine (→ C6)

- **FR-INV-01 (MUST)** Create an investigation from a failing test, a logged exception, or a user-opened ticket.
- **FR-INV-02 (MUST)** Collect evidence: source references, recent commits, related tests, logs/traces when available.
- **FR-INV-03 (MUST)** Produce ranked hypotheses with: description, affected component, confidence class (low/medium/high), supporting evidence, contradictory evidence, suggested next step.
- **FR-INV-04 (MUST)** Distinguish *confirmed observations* from *inferences* from *hypotheses* from *unknowns* in the UI. Visually distinct.
- **FR-INV-05 (SHOULD)** Investigation timeline with detection event, commits, logs, traces, tests, analysis steps, repair attempts, verification outcomes.

### 3.8 Autonomous repair engine (→ C7)

- **FR-REPAIR-01 (MUST)** Repair work happens in a disposable Git worktree or ephemeral clone; the user's working tree is never modified.
- **FR-REPAIR-02 (MUST)** The repair worker has no access to production credentials, deploy hooks, or push permissions.
- **FR-REPAIR-03 (MUST)** Each candidate records: plan, diff, reproducible command list, container digest, test results, static-analysis results, security findings.
- **FR-REPAIR-04 (MUST)** Candidates that fail verification are marked failed and are **not** auto-opened as PRs.
- **FR-REPAIR-05 (SHOULD)** Repair Arena compares multiple candidates side-by-side with the same criteria.
- **FR-REPAIR-06 (MUST)** No commit, push, merge, or deploy happens without explicit human approval captured in the audit log.

### 3.9 Independent verification engine (→ C8)

- **FR-VER-01 (MUST)** Verification is a logically separate pipeline from repair generation.
- **FR-VER-02 (MUST)** Verification inspects the full diff, attempts to reproduce the original failure, runs relevant + regression tests, static analysis, and security checks.
- **FR-VER-03 (MUST)** Verification states: not-started, running, passed, failed, partially-passed, inconclusive, blocked.
- **FR-VER-04 (MUST)** Passing tests are never presented as "correctness proven" — the report lists what was and was not verified.
- **FR-VER-05 (MUST)** Verification report is immutable once finalised; a new run creates a new report.

### 3.10 Security intelligence (→ C9)

- **FR-SEC-01 (MUST)** Semgrep scan at register-time and per-revision.
- **FR-SEC-02 (MUST)** Dependency vulnerability scan (OSV, GHSA, or equivalent).
- **FR-SEC-03 (MUST)** Secret detection (gitleaks or equivalent); secret *values* are never displayed in UI or logs.
- **FR-SEC-04 (SHOULD)** Container/image scan.
- **FR-SEC-05 (SHOULD)** Config/IaC scan.
- **FR-SEC-06 (MUST)** Each finding: id, severity, confidence, file/dependency, evidence snippet (redacted), description, impact, remediation, status, history.

### 3.11 Predictive risk intelligence (→ C10)

- **FR-RISK-01 (SHOULD)** Compute component risk from: churn, change frequency, dependency centrality, historical defects, coverage, test failure history, complexity.
- **FR-RISK-02 (MUST)** Every risk score includes a per-factor breakdown — no opaque numbers.
- **FR-RISK-03 (MAY)** ML model augmentation when an evaluation shows it beats the heuristic.

### 3.12 Engineering memory (→ C11)

- **FR-MEM-01 (MUST)** Store incidents, root causes, repair attempts, test outcomes, architectural decisions, release info, recurring defects.
- **FR-MEM-02 (MUST)** Memory is project-scoped and tenant-isolated.
- **FR-MEM-03 (MUST)** Full-text search over memory. pgvector embeddings added only when evaluation shows improvement over text search on a held-out set.
- **FR-MEM-04 (MUST)** Memory records are auditable and versioned.

### 3.13 Release Guardian (→ C12)

- **FR-REL-01 (SHOULD)** Read GitHub Actions status, map jobs to revisions.
- **FR-REL-02 (SHOULD)** Release readiness scorecard (tests, security, risk, CI).
- **FR-REL-03 (MUST)** No autonomous merge, deploy, or rollback.

### 3.14 Developer copilot and learning mode (→ C13)

- **FR-COP-01 (MUST)** Questions are answered using retrieved repository context and tool outputs; the answer cites source references at specific revisions.
- **FR-COP-02 (MUST)** The copilot states explicitly when information is insufficient instead of guessing.
- **FR-COP-03 (MUST)** Learning Mode presents the same facts with explanations and terminology help.

### 3.15 Audit and administration

- **FR-AUD-01 (MUST)** Every auth event, permission change, job action, L4/L5 approval is recorded in an append-only audit log, tenant-scoped.
- **FR-AUD-02 (MUST)** Audit records are filterable and exportable by org admins.

## 4. Non-functional requirements

### 4.1 Security
- **NFR-SEC-01 (MUST)** Untrusted repository code never executes on the host.
- **NFR-SEC-02 (MUST)** The host Docker socket is never mounted into an untrusted job container.
- **NFR-SEC-03 (MUST)** All repo content is treated as data for prompt-injection purposes.
- **NFR-SEC-04 (MUST)** Short-lived, job-scoped credentials for sandbox jobs.
- **NFR-SEC-05 (MUST)** Multi-tenant isolation verified by the Phase 8 test suite.
- **NFR-SEC-06 (MUST)** No secret values in logs, reports, PR bodies, or UI.
- **NFR-SEC-07 (MUST)** Threat model reviewed each major release.

### 4.2 Reliability
- **NFR-REL-01 (MUST)** Job lifecycle recoverable after worker crash (persistent queue + idempotent handlers).
- **NFR-REL-02 (MUST)** Health + readiness endpoints for every service.
- **NFR-REL-03 (SHOULD)** p95 API latency < 300 ms for metadata reads on the vertical-slice demo.

### 4.3 Performance
- **NFR-PERF-01 (SHOULD)** First structural overview for a 50k-LOC repo in < 5 minutes on reference hardware.
- **NFR-PERF-02 (SHOULD)** Test run overhead (wrapper + reporting) < 15 % vs. raw framework runtime.

### 4.4 Usability
- **NFR-USE-01 (MUST)** Every page has loading / error / empty / success / access-denied states.
- **NFR-USE-02 (MUST)** No dead controls.
- **NFR-USE-03 (SHOULD)** WCAG 2.1 AA for colour contrast and keyboard navigation.

### 4.5 Maintainability
- **NFR-MNT-01 (MUST)** Strong typing (TS strict; Python typed + Pydantic).
- **NFR-MNT-02 (MUST)** Modular monolith; microservices require an ADR.
- **NFR-MNT-03 (MUST)** Significant decisions recorded as ADRs.

### 4.6 Observability of RIZALO itself
- **NFR-OBS-01 (MUST)** Structured logs with correlation IDs.
- **NFR-OBS-02 (SHOULD)** OpenTelemetry instrumentation of the backend and workers.

### 4.7 Data
- **NFR-DAT-01 (MUST)** PostgreSQL is the source of truth.
- **NFR-DAT-02 (MUST)** All schema changes go through Alembic migrations.
- **NFR-DAT-03 (MUST)** Retention policies per entity are documented.

### 4.8 Compliance posture (initial)
- **NFR-COM-01 (MUST)** User-identifiable data stored only when necessary; email treated as private.
- **NFR-COM-02 (SHOULD)** Audit logs retained for ≥ 90 days (configurable per org).

### 4.9 Research reproducibility
- **NFR-RES-01 (MUST)** Every experiment records commit hash, container digest, seed, command.
- **NFR-RES-02 (MUST)** No fabricated citations, metrics, or results.

## 5. Interface requirements

- **IR-01 (MUST)** REST/JSON API defined in OpenAPI 3.1 at `docs/api/openapi.yaml` (Phase 2).
- **IR-02 (MUST)** Local Execution Agent protocol (auth, scope, cancellation, health) specified at `docs/architecture/local-agent-protocol.md`.
- **IR-03 (SHOULD)** Webhooks for GitHub events (push, PR, workflow_run).
- **IR-04 (MUST)** AI adapter contract at `docs/architecture/ai-adapter.md`; providers behind it are swappable without caller changes.

## 6. Traceability (capability → requirements)

| Capability | Requirements |
| --- | --- |
| C1 Register repo | FR-REPO-01..06, FR-ID-01..05 |
| C2 Project Brain | FR-BRAIN-01..07 |
| C3 Graph | FR-GRAPH-01..05 |
| C4 Testing | FR-TEST-01..08 |
| C5 Runtime | FR-RUN-01..04 |
| C6 Investigation | FR-INV-01..05 |
| C7 Repair | FR-REPAIR-01..06 |
| C8 Verification | FR-VER-01..05 |
| C9 Security | FR-SEC-01..06 |
| C10 Risk | FR-RISK-01..03 |
| C11 Memory | FR-MEM-01..04 |
| C12 Release | FR-REL-01..03 |
| C13 Copilot | FR-COP-01..03 |

## 7. Out of scope (reiterated)

Per PRD §3.2 non-goals. The SRS does not define behaviour for anything outside those goals.

## 8. Open items for Phase 2 architecture

- Sandbox isolation ADR (ADR-0005).
- Graph DB switchover criteria.
- pgvector introduction criteria.
- Local agent protocol.
- OTLP ingestion scope for Phase 6.
