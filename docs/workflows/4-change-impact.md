# Workflow 4 — Change impact analysis

```mermaid
sequenceDiagram
    participant WH as GitHub webhook
    participant API as API gateway
    participant SCAN as Scan worker
    participant GR as Graph service
    participant TEST as Testing service
    participant RISK as Risk service
    participant FE as Frontend

    WH->>API: push event
    API->>SCAN: enqueue incremental scan
    SCAN->>GR: refresh symbols + edges for changed files
    GR->>TEST: compute impacted tests (symbol-dep + coverage history)
    TEST-->>GR: test selection with explanation
    GR->>RISK: recompute component risk for touched modules
    RISK-->>GR: updated scores + factor breakdown
    GR-->>FE: impact report (via WebSocket)
```

**Exit criterion:** given a commit, the user sees changed files, reachable symbols, selected tests with a per-test *why*, and updated risk scores with the per-factor breakdown.
