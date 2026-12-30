# Migrations

**Status:** Phase 2 draft. Alembic realises `schema-v0.md` in Phase 4.

## Rules

- Every schema change is an Alembic revision. No ad-hoc DDL in the running system.
- Revisions are **forward-only** in production. A revert is a new forward revision.
- Dangerous changes (drop column, type change on a large table, index creation) use the pattern:
  1. Add new column / index concurrently.
  2. Backfill in a dedicated job.
  3. Dual-write period.
  4. Switch reads.
  5. Remove old column.
- Migrations are tested in CI against a real PG 16 container.

## Naming

`YYYYMMDD_HHMM_<slug>.py` with a deterministic revision id. Revision metadata includes an impact note (locking? data copy? downtime?).

## Zero-downtime patterns

- `CREATE INDEX CONCURRENTLY` only.
- `ALTER TABLE … ADD COLUMN … DEFAULT …` must be NULLABLE then backfilled.
- Foreign keys added as `NOT VALID` then `VALIDATE CONSTRAINT`.

## Pre-production smoke

A `smoke` migration environment runs every migration on a copy of a reference dataset before production.
