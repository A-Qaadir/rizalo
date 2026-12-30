# Workflow 3 — Autonomous repair (sandboxed) → independent verification

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as API gateway
    participant REP as Repair service
    participant WT as Disposable worktree
    participant AI as AI adapter
    participant SBX as Sandbox (repair pool)
    participant TEST as Testing worker
    participant SEC as Security worker
    participant VER as Verifier service
    participant SBX2 as Sandbox (verifier pool)
    participant PG as PostgreSQL

    U->>FE: Create repair plan from investigation
    FE->>API: POST /investigations/{id}/repairs/plans
    API->>REP: create plan
    REP->>PG: insert plan

    U->>FE: Generate candidate(s)
    FE->>API: POST /repair-plans/{id}/candidates
    API->>REP: enqueue
    REP->>WT: fresh worktree at revision
    REP->>AI: generate patch (structured diff, allowlisted tools)
    AI-->>REP: diff + reasoning
    REP->>WT: apply diff
    REP->>SBX: run tests + static + security
    SBX-->>REP: results
    REP->>PG: candidate state → ready (not applied to main)

    U->>FE: Request independent verification
    FE->>API: POST /repair-candidates/{id}/verifications
    API->>VER: verify
    VER->>SBX2: reproduce failure attempt
    VER->>SBX2: select tests via own impact graph
    VER->>SBX2: run tests + static + security
    SBX2-->>VER: results
    VER->>PG: immutable verification report

    U->>FE: Review diff + verification report
    U->>FE: Approve (explicit, L4)
    FE->>API: POST /repair-candidates/{id}/approvals
    API->>REP: record approval
    REP->>GH: open PR (read-only install must have PR scope added)
    Note over REP,GH: L5 (merge/deploy) remains a manual action
```

**Exit criterion:** candidate reaches L4 only with a passed or partially-passed verification report, user-approved; L5 is always a manual action.
