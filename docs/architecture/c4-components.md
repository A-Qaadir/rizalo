# C4 — Components per module

**Status:** Phase 2 draft. One section per module A–L (master spec Part 4). Each section states components, their interactions, and the data they own.

---

## A — Project Brain (repository intelligence)

```mermaid
flowchart LR
    REG[Repo registration API] --> SCAN
    SCAN[Scan orchestrator] --> LANG[Language detector]
    SCAN --> FS[Repo filesystem reader]
    FS -->|GitHub| GH_READ[GitHub reader]
    FS -->|Local| LA_READ[Local agent reader]
    LANG --> PARSE[Tree-sitter parser]
    PARSE --> SYM[Symbol indexer]
    PARSE --> DEP[Dependency extractor]
    SYM --> PG[(PG: code_symbols)]
    DEP --> PG2[(PG: code_relationships, dependencies)]
    SCAN --> IDX[Semantic index writer]
    IDX --> PG3[(PG: repository_files)]
```

**Owns:** `repositories`, `repository_revisions`, `repository_files`, `code_symbols`, `code_relationships`, `dependencies`.

**Public APIs:** `POST /projects/{id}/repositories`, `POST /repositories/{id}/scans`, `GET /repositories/{id}/overview`, `GET /repositories/{id}/symbols`.

---

## B — Software Intelligence Graph

```mermaid
flowchart LR
    Q[Graph query API] --> READER[PG graph reader]
    READER --> PG[(PG: code_symbols + code_relationships)]
    Q --> IMPACT[Impact analyzer]
    IMPACT --> PG
    FE[Frontend React Flow] <--> Q
```

**Owns:** no new tables; reads A's tables with computed edges.

**Public APIs:** `GET /repositories/{id}/graph`, `POST /graph/queries` (filtered views), `POST /graph/impact` (given changed files, return reachable symbols + tests).

**Switch to dedicated graph DB** only under the ADR-0003 criteria (query p95 > 500 ms on a 500k-symbol repo despite indexes, or query language becomes a bottleneck).

---

## C — Testing Intelligence

```mermaid
flowchart LR
    DISC[Test discoverer] --> PG[(PG: test_suites, tests)]
    RUN[Test runner] --> SBX[(Sandbox)]
    RUN --> PG2[(PG: test_runs, test_results)]
    COV[Coverage analyzer] --> PG3[(PG: coverage_records)]
    GEN[AI test generator] --> AI[AI adapter]
    GEN --> RUN
    SEL[Change-impact selector] --> GRAPH[Module B]
    SEL --> PG
```

**Owns:** `test_suites`, `tests`, `test_runs`, `test_results`, `coverage_records`, `mutation_results`.

**Public APIs:** `POST /repositories/{id}/tests/runs`, `GET /test-runs/{id}`, `POST /repositories/{id}/tests/generate`, `POST /repositories/{id}/tests/select` (change-impact).

---

## D — Runtime Intelligence

```mermaid
flowchart LR
    INGEST[OTLP ingester] --> NORM[Normalizer]
    NORM --> CORR[Correlator]
    CORR --> PG[(PG: services, incidents, *_references)]
    CORR -->|evidence pointer| INV[Investigation engine]
```

**Owns:** `services`, `telemetry_sources`, `incidents`, `log_references`, `trace_references`, `metric_references`, `incident_events`.

**Public APIs:** `POST /tenants/{id}/telemetry/otlp` (optional), `GET /services`, `GET /incidents/{id}`.

Note: RIZALO *references* raw telemetry by id and time range, it does not duplicate it. If you don't integrate OTel, Runtime Intelligence stays empty — no fake data.

---

## E — Investigation Engine

```mermaid
flowchart TB
    OPEN[Open investigation] --> EVID[Evidence collector]
    EVID --> A_MOD[Project Brain]
    EVID --> B_MOD[Graph]
    EVID --> C_MOD[Testing]
    EVID --> D_MOD[Runtime]
    EVID --> J_MOD[Memory]
    EVID --> HYP[Hypothesis generator]
    HYP --> AI[AI adapter]
    HYP --> RANK[Hypothesis ranker]
    RANK --> PG[(PG: investigations, hypotheses, evidence, findings)]
    PG --> UI[Investigation workspace UI]
```

**Owns:** `investigations`, `hypotheses`, `evidence`, `findings`, `investigation_actions`.

**Public APIs:** `POST /projects/{id}/investigations`, `GET /investigations/{id}`, `POST /investigations/{id}/hypotheses/rerank`, `POST /investigations/{id}/evidence`.

---

## F — Autonomous Repair Engine

```mermaid
flowchart TB
    PLAN[Repair planner] --> AI[AI adapter]
    PLAN --> CTX[Context gatherer]
    CTX --> A_MOD[Project Brain]
    PLAN --> WT[Disposable worktree]
    WT --> APPLY[Patch applier]
    APPLY --> SBX[(Sandbox)]
    SBX --> C_MOD[Testing]
    SBX --> H_MOD[Security]
    APPLY --> DIFF[Diff builder]
    DIFF --> PG[(PG: repair_plans, repair_candidates, repair_files)]
```

**Owns:** `repair_plans`, `repair_candidates`, `repair_files`, `repair_runs`, `repair_results`.

**Public APIs:** `POST /investigations/{id}/repairs/plans`, `POST /repair-plans/{id}/candidates`, `GET /repair-candidates/{id}`, `GET /repair-candidates/{id}/diff`.

**Hard rule:** F has no push, merge, deploy, or rollback capability.

---

## G — Independent Verification Engine

```mermaid
flowchart LR
    SUB[Submit candidate] --> VER[Verifier orchestrator]
    VER --> ISO[Independent sandbox<br/>different pool, different test selection]
    ISO --> TRY_REPRO[Reproduce original failure]
    ISO --> TESTS[Run relevant + regression tests]
    ISO --> STATIC[Static analysis]
    ISO --> SEC[Security checks]
    TRY_REPRO --> REP[Verification report builder]
    TESTS --> REP
    STATIC --> REP
    SEC --> REP
    REP --> PG[(PG: verification_reports)]
```

**Owns:** `verification_reports`, `approval_records` (jointly with platform).

**Public APIs:** `POST /repair-candidates/{id}/verifications`, `GET /verification-reports/{id}`.

**Independence invariants:**
- The verifier never calls the repair generator.
- The verifier selects tests from its own change-impact computation, not from a list the generator produced.
- Verification states are immutable once finalised.

---

## H — Security Intelligence

```mermaid
flowchart LR
    SCAN[Security scan orchestrator] --> SEM[Semgrep runner]
    SCAN --> DEP[Dependency scanner]
    SCAN --> SECRET[Secret scanner]
    SCAN --> CFG[Config / IaC scanner]
    SEM --> NORM[Finding normalizer]
    DEP --> NORM
    SECRET --> NORM
    CFG --> NORM
    NORM --> DEDUP[Deduplicator]
    DEDUP --> PG[(PG: security_scans, security_findings, vulnerability_records)]
```

**Owns:** `security_scans`, `security_findings`, `vulnerability_records`.

**Public APIs:** `POST /repositories/{id}/security/scans`, `GET /security-findings`, `PATCH /security-findings/{id}` (status update).

**Secret values never leave the scanner process:** the normalizer stores a redacted fingerprint only.

---

## I — Predictive Risk Intelligence

```mermaid
flowchart LR
    COLLECT[Factor collectors] --> CHURN[Churn]
    COLLECT --> CENT[Dependency centrality]
    COLLECT --> DEF[Historical defects]
    COLLECT --> COV[Coverage]
    COLLECT --> CPX[Complexity]
    CHURN --> SCORER
    CENT --> SCORER
    DEF --> SCORER
    COV --> SCORER
    CPX --> SCORER
    SCORER[Explainable scorer] --> PG[(PG: risk_assessments, risk_factors, risk_history)]
```

**Owns:** `risk_assessments`, `risk_factors`, `risk_history`.

**Public APIs:** `GET /repositories/{id}/risk`, `GET /components/{id}/risk/explain`.

**Starts as a transparent weighted heuristic.** ML augmentation only after RQ-style evaluation beats heuristic.

---

## J — Engineering Memory

```mermaid
flowchart LR
    WRITE[Memory writer] --> PG[(PG: engineering_memory, incident_history, repair_history)]
    SEARCH[Memory searcher] --> FTS[PG full-text search]
    SEARCH -->|flag-gated| VEC[pgvector]
    E_MOD[Investigation] <--> SEARCH
```

**Owns:** `engineering_memory`, `architectural_decisions`, `incident_history`, `repair_history`.

**Public APIs:** `POST /projects/{id}/memory`, `GET /projects/{id}/memory/search`.

**pgvector gate:** only enable embeddings when an evaluation on a held-out set shows improvement over full-text search.

---

## K — Release Guardian

```mermaid
flowchart LR
    GH_WEBHOOK[GitHub webhook] --> READER[Workflow-run reader]
    READER --> SCORER[Readiness scorer]
    SCORER --> TESTS[C: tests]
    SCORER --> SEC[H: security]
    SCORER --> RISK[I: risk]
    SCORER --> REP[Readiness report]
```

**Owns:** no new primary entities; views on existing ones + webhook event log.

**Public APIs:** `GET /releases/{id}/readiness`, webhook `POST /integrations/github/webhook`.

**No autonomous merge/deploy/rollback.**

---

## L — Developer Copilot

```mermaid
flowchart LR
    Q[Chat question] --> ROUTER[Intent router]
    ROUTER --> RETRIEVE[Retriever]
    RETRIEVE --> A_MOD[Project Brain]
    RETRIEVE --> B_MOD[Graph]
    RETRIEVE --> J_MOD[Memory]
    ROUTER --> TOOLS[Tool invoker]
    TOOLS --> C_MOD[Testing]
    TOOLS --> H_MOD[Security]
    RETRIEVE --> ANSWER[Answer composer]
    ANSWER --> AI[AI adapter]
    ANSWER --> UI[Chat UI with source refs]
```

**Owns:** `copilot_conversations`, `copilot_messages`.

**Public APIs:** `POST /projects/{id}/copilot/conversations`, `POST /conversations/{id}/messages`.

**Grounding is mandatory:** answers include source refs (file + line range + revision) or the answer explicitly says "insufficient information."
