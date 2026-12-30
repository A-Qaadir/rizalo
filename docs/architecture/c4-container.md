# C4 — Containers

**Status:** Phase 2 draft.

Logical containers inside RIZALO. A "container" here is a unit with its own runtime (process/pod), not a Docker container specifically.

```mermaid
flowchart TB
    subgraph Browser
        FE[Next.js frontend]
    end

    subgraph ControlPlane["Control plane"]
        API[FastAPI API gateway]
        AUTH[Auth / RBAC service module]
        PROJ[Project / repo service module]
        JOBS[Job service module]
        AUDIT[Audit module]
        AI[AI adapter service module]
    end

    subgraph Workers["Worker plane"]
        W_SCAN[Repo scan worker]
        W_PARSE[AST / symbol worker]
        W_TEST[Test runner worker]
        W_SEC[Security scanner worker]
        W_REPAIR[Repair worker]
        W_VER[Verifier worker]
        W_MEM[Memory worker]
        W_RISK[Risk worker]
        W_INV[Investigation worker]
    end

    subgraph Datastores["Data"]
        PG[(PostgreSQL 16)]
        REDIS[(Redis)]
        OBJ[(S3-compatible<br/>object storage)]
    end

    subgraph Sandbox["Execution sandbox pool"]
        SBX[[Disposable sandbox pods]]
    end

    LA[Local Execution Agent]
    GH[(GitHub)]
    LLM[(AI provider)]

    FE <-->|HTTPS/JSON| API
    API --> AUTH
    API --> PROJ
    API --> JOBS
    API --> AUDIT
    API --> AI
    JOBS --> REDIS
    JOBS --> PG
    AUDIT --> PG
    PROJ --> PG
    AUTH --> PG
    AI -->|outbound| LLM

    JOBS -. dispatches .-> W_SCAN & W_PARSE & W_TEST & W_SEC & W_REPAIR & W_VER & W_MEM & W_RISK & W_INV

    W_SCAN --> PG & OBJ
    W_PARSE --> PG & OBJ
    W_TEST --> SBX
    W_SEC --> SBX
    W_REPAIR --> SBX
    W_VER --> SBX
    W_MEM --> PG
    W_RISK --> PG
    W_INV --> PG & OBJ

    W_SCAN <-->|per project| GH
    W_SCAN <-->|per project| LA
```

## Containers

| # | Container | Runtime | Responsibility | Scaling signal |
| --- | --- | --- | --- | --- |
| 1 | Next.js frontend | Node / Edge | UI. | CPU + WebSocket fan-out. |
| 2 | FastAPI API gateway | Python 3.12 + Uvicorn | Auth, REST API, WebSocket, dispatch. | p95 latency. |
| 3 | Workers (×9 roles) | Python 3.12 + arq/rq | Bounded jobs. | Queue depth per role. |
| 4 | Execution sandbox pool | Isolated runtime (see ADR-0002) | Run untrusted code. | Pending-job count. |
| 5 | PostgreSQL 16 | Managed or self-hosted | Source of truth. | Storage + QPS. |
| 6 | Redis | Managed or self-hosted | Caching, locks, queue coordination. | Memory. |
| 7 | Object storage | S3-compatible | Scan artifacts, logs, verification bundles. | Storage. |
| 8 | Local Execution Agent | Python binary | Runs where the local repo lives. | 1 per installation. |

## Deployment variants

| Variant | Where containers run |
| --- | --- |
| **Local dev** | Docker Compose: API, workers, PG, Redis, MinIO on one machine. Sandbox = rootless Docker + gVisor (see ADR-0002). |
| **Self-hosted single-node** | Same as local dev + TLS termination + persistent volumes. |
| **Cloud control plane** | API + workers + datastores in a cloud VPC; sandbox pool isolated in a sibling VPC. |
| **Hybrid** | Cloud control plane + Local Agent reaches into user-side repos; no inbound from cloud into user network. |

## Modular monolith note

API, auth, project, jobs, audit, AI adapter ship as modules of **one FastAPI process** initially. Workers run as separate processes but share the same codebase. Microservices only when an ADR records a specific trigger (hot path contention, independent scaling, team ownership boundary).
