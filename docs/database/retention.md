# Retention

**Status:** Phase 2 draft.

Per-entity retention. Numbers are defaults; each org may configure overrides within platform-enforced bounds.

| Entity | Default retention | Notes |
| --- | --- | --- |
| audit_logs | 365 days (min 90) | Append-only; export job available. |
| sessions | 90 days after revocation | Hashed refresh only. |
| jobs + job_events | 60 days | `outputs_ref` cleaned by object-storage lifecycle. |
| test_runs + test_results + coverage_records | 180 days | Downsample old runs to aggregates. |
| incidents + incident_events + *_references | 365 days | External telemetry retention governs the pointed-to data. |
| investigations + hypotheses + evidence + findings | 2 years | Decisions matter long-term. |
| repair_candidates + repair_runs + repair_results | 1 year | Diffs and sandbox outputs. |
| verification_reports + approval_records | 2 years (min 1) | Required for compliance narratives. |
| security_findings + vulnerability_records | 2 years | Status transitions preserved. |
| risk_assessments + risk_factors | 1 year | `risk_history` keeps the time series. |
| engineering_memory + architectural_decisions | Indefinite (soft-delete) | Rotate via org policy. |
| notifications | 90 days | Delivery evidence only. |
| sandbox workspaces | ephemeral; destroyed on job completion | Never persisted. |

## Deletion mechanics

- Soft-delete (`deleted_at`) for user-visible records.
- Hard-delete via async job after `deleted_at + 30 days`, respecting legal holds.
- Right-to-erasure: organization admin triggers; platform executes within 30 days and emits an audit record.
- Object storage uses lifecycle rules keyed to the object's `tenant_id` tag.
