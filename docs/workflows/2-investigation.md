# Workflow 2 — Failure investigation

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as API gateway
    participant INV as Investigation service
    participant EV as Evidence collector
    participant BRAIN as Project Brain
    participant GR as Graph
    participant TEST as Testing
    participant RUN as Runtime intel
    participant MEM as Engineering memory
    participant AI as AI adapter

    U->>FE: Open investigation from failing test / exception / ticket
    FE->>API: POST /projects/{id}/investigations
    API->>INV: create
    INV->>EV: collect evidence
    EV->>BRAIN: source refs around failure
    EV->>GR: reachable symbols / impact cone
    EV->>TEST: related tests + historical runs
    EV->>RUN: logs / traces / metrics by time window
    EV->>MEM: similar past incidents
    EV-->>INV: evidence bundle

    INV->>AI: rank hypotheses given evidence (structured output)
    AI-->>INV: ranked hypotheses + confidence + supporting / contradicting refs
    INV-->>FE: investigation + hypotheses + timeline

    U->>FE: Inspect, add evidence, mark observations
    FE->>API: POST /investigations/{id}/evidence
    API->>INV: append + rerank
    INV->>AI: rerank
    AI-->>INV: new ranking
    INV-->>FE: update
```

**Exit criterion:** ranked hypotheses visible with evidence of each stance (supports / contradicts) and sources visible to the user, distinguishable from confirmed observations and from unknowns.
