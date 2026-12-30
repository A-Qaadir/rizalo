# Workflow 1 — New project onboarding

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as API gateway
    participant AUTH as Auth / RBAC
    participant PROJ as Project service
    participant JOBS as Job service
    participant SCAN as Scan worker
    participant GH as GitHub / Local Agent
    participant SBX as Sandbox (optional)
    participant PG as PostgreSQL
    participant BRAIN as Brain / Graph builders

    U->>FE: Create workspace, create project
    FE->>API: POST /workspaces/{id}/projects
    API->>AUTH: Check RBAC
    API->>PROJ: create
    PROJ->>PG: insert project
    PG-->>PROJ: id
    PROJ-->>API: project
    API-->>FE: 201

    U->>FE: Register repository
    FE->>API: POST /projects/{id}/repositories
    API->>AUTH: Check RBAC + install access
    API->>PROJ: register
    PROJ->>PG: insert repository
    API-->>FE: 201 + Repository

    U->>FE: Start scan
    FE->>API: POST /repositories/{id}/scans
    API->>JOBS: enqueue scan
    JOBS->>PG: insert job(queued)
    JOBS-->>API: job
    API-->>FE: 202 + job

    JOBS->>SCAN: dispatch
    SCAN->>GH: read files (read-only)
    SCAN->>PG: upsert revision + files
    SCAN->>BRAIN: parse + index
    BRAIN->>PG: insert symbols + relationships + dependencies
    SCAN->>PG: job completed
    FE-->>FE: WebSocket progress → overview
```

**Exit criterion:** the user sees a repository overview with real extracted symbols and dependencies, and can click any claim to land on the referenced source lines at the scanned revision.
