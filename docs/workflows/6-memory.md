# Workflow 6 — Engineering memory capture + retrieval

```mermaid
sequenceDiagram
    participant INV as Investigation service
    participant REP as Repair service
    participant VER as Verifier
    participant MEM as Memory service
    participant PG as PostgreSQL
    participant NEWINV as Future investigation

    INV->>MEM: on close, append investigation record
    REP->>MEM: on candidate landed, append repair record
    VER->>MEM: verification outcome (even inconclusive)
    MEM->>PG: engineering_memory (tsvector)
    Note over MEM: pgvector embedding only if RQ4 shows benefit

    NEWINV->>MEM: search(project, query, k)
    MEM-->>NEWINV: ranked memory records with ptrs
    NEWINV->>NEWINV: use as evidence (marked untrusted for prompt-injection)
```

**Exit criterion:** memory entries are tenant/project-scoped, searchable, auditable, and surfaced during new investigations with explicit markers that they are memory (not fresh ground truth).
