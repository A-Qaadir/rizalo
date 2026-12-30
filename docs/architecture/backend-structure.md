# Backend structure

**Status:** Phase 2 draft.

FastAPI modular monolith. Workers share the same codebase but ship as separate processes.

```
backend/
  pyproject.toml
  alembic.ini
  alembic/
    versions/
  app/
    main.py                         # FastAPI app factory
    settings.py                     # Pydantic Settings
    logging.py                      # structlog config
    api/
      deps.py                       # DI: session, current user, scopes
      errors.py                     # typed error envelope
      router.py                     # mounts module routers
      v1/
        auth.py
        organizations.py
        workspaces.py
        projects.py
        repositories.py
        scans.py
        brain.py
        graph.py
        testing.py
        runtime.py
        investigations.py
        repairs.py
        verifications.py
        security.py
        risk.py
        memory.py
        releases.py
        copilot.py
        integrations_github.py
        jobs.py
        audit.py
        health.py
    core/
      security/                     # password hashing, token helpers, PII redaction
      authz/                        # RBAC + autonomy policy evaluator
      tenancy.py                    # tenant-scope decorator + query filters
      correlation.py                # correlation-id context var
      pagination.py
      time.py
      idempotency.py
    auth/                           # user, session, token, RBAC models + service
    organizations/
    workspaces/
    projects/
    repositories/
    repository_intelligence/        # Module A
    software_graph/                 # Module B
    testing/                        # Module C
    runtime/                        # Module D
    investigations/                 # Module E
    repairs/                        # Module F
    verification/                   # Module G
    security/                       # Module H
    risk/                           # Module I
    memory/                         # Module J
    releases/                       # Module K
    copilot/                        # Module L
    agents/
      local_agent_protocol.py       # typed messages, auth
    jobs/
      queue.py                      # arq/rq wrapper
      lifecycle.py                  # state machine
      cancellation.py
    audit/
    integrations/
      github/
      opentelemetry/
      semgrep/
      osv/
    database/
      base.py                       # SQLAlchemy Base, mixins
      session.py                    # sessionmaker, scoped sessions
      engines.py
    schemas/                        # Pydantic request/response models
    services/                       # cross-module orchestration
    ai/                             # AI adapter — see ai-adapter.md
    workers/
      scan_worker.py
      parse_worker.py
      test_worker.py
      security_worker.py
      repair_worker.py
      verifier_worker.py
      memory_worker.py
      risk_worker.py
      investigation_worker.py
      base.py                       # retry, timeout, cancellation
    sandbox/
      interface.py                  # Sandbox protocol
      docker_rootless.py            # default backend (ADR-0002)
      gvisor.py                     # future
    tests/
      unit/
      integration/
      security/
      tenant_isolation/
```

## Conventions

- **Pydantic v2** models everywhere. Request/response in `schemas/`; ORM in `<module>/models.py`.
- **SQLAlchemy 2.0** with `AsyncSession`. Every query scoped to the current tenant via `core/tenancy.py`.
- **RBAC evaluated server-side** on every endpoint via `core/authz/`. The autonomy policy (L0–L5) is a separate check.
- **Structured errors.** All responses use the error envelope in `api/errors.py`.
- **Jobs are idempotent.** A worker re-running a job must not create duplicates. Use external idempotency keys for state transitions.
- **Health & readiness.** `/healthz` (process up), `/readyz` (dependencies reachable).
- **Correlation IDs.** Generated at the edge; propagated to workers and the AI adapter.
- **No business logic in API handlers.** Handlers call `services/`.

## Module interface pattern

Every module exposes:

- `models.py` — ORM.
- `schemas.py` — Pydantic.
- `service.py` — orchestration; depends on repositories and the adapter.
- `repository.py` — SQL-level access (tenant-scoped).
- `router.py` — FastAPI router.
- `tests/` — unit + integration.

## Tenancy

All domain tables carry `tenant_id` (UUID). `core/tenancy.py` injects a `WHERE tenant_id = :current_tenant` clause via a SQLAlchemy event. **Bypassing requires an explicit `admin_elevation` context** — rare, logged, and audit-emitting.

## Permissions evaluation

```
request → auth middleware (session → user)
       → tenancy middleware (resolve tenant from path)
       → RBAC guard (role has permission on resource)
       → autonomy guard (operation's L0..L5 allowed for this tenant)
       → handler → service → repository → DB
```

A handler never trusts path parameters: the service always re-resolves the entity with tenant + RBAC checks.

## Observability

- `structlog` with ECS-shaped fields.
- OpenTelemetry instrumentation for the FastAPI app and SQLAlchemy.
- Workers emit the same correlation ID carried from the job spec.
