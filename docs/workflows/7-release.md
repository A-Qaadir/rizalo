# Workflow 7 — Release readiness (Release Guardian)

```mermaid
sequenceDiagram
    participant GH as GitHub Actions
    participant WH as GitHub webhook
    participant API as API gateway
    participant REL as Release Guardian
    participant TEST as Testing
    participant SEC as Security
    participant RISK as Risk
    participant FE as Frontend
    actor H as Human approver

    GH->>WH: workflow_run.completed
    WH->>API: event
    API->>REL: evaluate
    REL->>TEST: pass/fail summary for the SHA
    REL->>SEC: unresolved findings ≥ severity
    REL->>RISK: risk delta for the change
    REL-->>FE: readiness scorecard

    H->>FE: Review scorecard
    H->>FE: Merge / deploy (performed in the user's own tooling)
    Note over REL,H: RIZALO never performs merge or deploy itself.
```

**Exit criterion:** the scorecard shows ✅ / ⚠️ / ❌ per gate with a drill-down to the evidence; no autonomous action.
