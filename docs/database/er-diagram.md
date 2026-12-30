# ER diagram — schema v0

**Status:** Phase 2 draft. Normative SQL lives in `schema-v0.md`; this file is the readable overview.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ORG_MEMBERS : has
    ORGANIZATIONS ||--o{ WORKSPACES : owns
    USERS ||--o{ ORG_MEMBERS : belongs_to
    USERS ||--o{ SESSIONS : has
    WORKSPACES ||--o{ WORKSPACE_MEMBERS : has
    USERS ||--o{ WORKSPACE_MEMBERS : belongs_to
    WORKSPACES ||--o{ PROJECTS : contains
    PROJECTS ||--o{ REPOSITORIES : links
    REPOSITORIES ||--o{ REPOSITORY_REVISIONS : revisions
    REPOSITORY_REVISIONS ||--o{ REPOSITORY_FILES : files
    REPOSITORY_FILES ||--o{ CODE_SYMBOLS : contains
    CODE_SYMBOLS ||--o{ CODE_RELATIONSHIPS : from
    CODE_SYMBOLS ||--o{ CODE_RELATIONSHIPS : to
    REPOSITORIES ||--o{ DEPENDENCIES : declares
    REPOSITORIES ||--o{ TEST_SUITES : holds
    TEST_SUITES ||--o{ TESTS : contains
    REPOSITORIES ||--o{ TEST_RUNS : runs
    TEST_RUNS ||--o{ TEST_RESULTS : results
    REPOSITORIES ||--o{ COVERAGE_RECORDS : coverage
    REPOSITORIES ||--o{ INCIDENTS : reports
    INCIDENTS ||--o{ INVESTIGATIONS : opens
    INVESTIGATIONS ||--o{ HYPOTHESES : ranks
    INVESTIGATIONS ||--o{ EVIDENCE : collects
    INVESTIGATIONS ||--o{ FINDINGS : produces
    INVESTIGATIONS ||--o{ REPAIR_PLANS : triggers
    REPAIR_PLANS ||--o{ REPAIR_CANDIDATES : contains
    REPAIR_CANDIDATES ||--o{ REPAIR_FILES : touches
    REPAIR_CANDIDATES ||--o{ REPAIR_RUNS : executes
    REPAIR_RUNS ||--o{ REPAIR_RESULTS : outputs
    REPAIR_CANDIDATES ||--o{ VERIFICATION_REPORTS : verified_by
    REPAIR_CANDIDATES ||--o{ APPROVAL_RECORDS : gated_by
    REPOSITORIES ||--o{ SECURITY_SCANS : scans
    SECURITY_SCANS ||--o{ SECURITY_FINDINGS : finds
    PROJECTS ||--o{ RISK_ASSESSMENTS : assesses
    RISK_ASSESSMENTS ||--o{ RISK_FACTORS : composed_of
    PROJECTS ||--o{ ENGINEERING_MEMORY : remembers
    PROJECTS ||--o{ ARCHITECTURAL_DECISIONS : decides
    PROJECTS ||--o{ INCIDENT_HISTORY : history
    PROJECTS ||--o{ REPAIR_HISTORY : history
    PROJECTS ||--o{ JOBS : spawns
    JOBS ||--o{ JOB_EVENTS : events
    ORGANIZATIONS ||--o{ AUDIT_LOGS : auditable
    ORGANIZATIONS ||--o{ INTEGRATIONS : configures
    USERS ||--o{ NOTIFICATIONS : receives
    ORGANIZATIONS ||--o{ AGENT_INSTANCES : installations
```

## Rules

- Every domain table holds `tenant_id` (UUID) and a `(tenant_id, …)` composite index on query-hot columns.
- Soft deletes via `deleted_at` on user-visible records; hard delete via admin export job.
- `created_at`, `updated_at` present on every record (UTC, timezone-aware).
- JSON columns carry a top-level `schema_version` integer so we can migrate structure.
