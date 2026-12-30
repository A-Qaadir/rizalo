# Schema v0 — normative DDL draft

**Status:** Phase 2 draft. PostgreSQL 16. Not yet migrated.

This file is the *source of truth* that Alembic migrations in Phase 4 realise. Where this file and the ER diagram disagree, this file wins.

Conventions:

- All ids are UUID v7 (time-ordered). Generated server-side.
- Timestamps are `TIMESTAMPTZ`.
- Every domain table carries `tenant_id UUID NOT NULL` with a FK to `organizations(id)` (or the concrete tenant table).
- Indexes shown here are the minimum; query-plan review in Phase 4 may add more.

## Identity

```sql
CREATE TABLE organizations (
  id            UUID PRIMARY KEY,
  slug          TEXT UNIQUE NOT NULL,
  name          TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at    TIMESTAMPTZ
);

CREATE TABLE users (
  id             UUID PRIMARY KEY,
  email          CITEXT UNIQUE NOT NULL,
  password_hash  TEXT,                 -- argon2id; null if SSO-only
  full_name      TEXT,
  is_active      BOOLEAN NOT NULL DEFAULT TRUE,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
  id              UUID PRIMARY KEY,
  user_id         UUID NOT NULL REFERENCES users(id),
  refresh_hash    TEXT NOT NULL,
  user_agent      TEXT,
  ip              INET,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at      TIMESTAMPTZ NOT NULL,
  revoked_at      TIMESTAMPTZ
);
CREATE INDEX ON sessions(user_id) WHERE revoked_at IS NULL;

CREATE TYPE role AS ENUM ('owner','admin','developer','reviewer','viewer');

CREATE TABLE organization_members (
  organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role            role NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (organization_id, user_id)
);

CREATE TABLE workspaces (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL REFERENCES organizations(id),
  slug            TEXT NOT NULL,
  name            TEXT NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at      TIMESTAMPTZ,
  UNIQUE (tenant_id, slug)
);

CREATE TABLE workspace_members (
  workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role            role NOT NULL,
  PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE projects (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL REFERENCES organizations(id),
  workspace_id    UUID NOT NULL REFERENCES workspaces(id),
  slug            TEXT NOT NULL,
  name            TEXT NOT NULL,
  autonomy_max    SMALLINT NOT NULL DEFAULT 3,  -- L0..L5
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at      TIMESTAMPTZ,
  UNIQUE (workspace_id, slug)
);
CREATE INDEX ON projects(tenant_id);
```

## Repositories and code intelligence

```sql
CREATE TYPE repo_kind AS ENUM ('github','local');
CREATE TYPE scan_state AS ENUM ('queued','running','completed','failed','cancelled','timed_out');

CREATE TABLE repositories (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  kind            repo_kind NOT NULL,
  external_id     TEXT,                              -- GitHub repo id for kind='github'
  display_name    TEXT NOT NULL,
  default_branch  TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at      TIMESTAMPTZ
);
CREATE INDEX ON repositories(project_id);
CREATE INDEX ON repositories(tenant_id);

CREATE TABLE repository_revisions (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  repository_id   UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
  commit_sha      TEXT NOT NULL,
  branch          TEXT,
  tag             TEXT,
  committed_at    TIMESTAMPTZ,
  message         TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (repository_id, commit_sha)
);
CREATE INDEX ON repository_revisions(tenant_id, repository_id);

CREATE TABLE repository_files (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  revision_id     UUID NOT NULL REFERENCES repository_revisions(id) ON DELETE CASCADE,
  path            TEXT NOT NULL,
  size_bytes      BIGINT,
  language        TEXT,
  file_hash       TEXT,
  UNIQUE (revision_id, path)
);
CREATE INDEX ON repository_files(tenant_id, revision_id);

CREATE TYPE symbol_kind AS ENUM ('module','class','function','method','interface','type','variable');

CREATE TABLE code_symbols (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  revision_id     UUID NOT NULL REFERENCES repository_revisions(id) ON DELETE CASCADE,
  file_id         UUID NOT NULL REFERENCES repository_files(id) ON DELETE CASCADE,
  kind            symbol_kind NOT NULL,
  name            TEXT NOT NULL,
  qualified_name  TEXT NOT NULL,
  start_line      INT NOT NULL,
  end_line        INT NOT NULL,
  signature       TEXT,
  docstring       TEXT,
  parent_id       UUID REFERENCES code_symbols(id) ON DELETE SET NULL
);
CREATE INDEX ON code_symbols(tenant_id, revision_id);
CREATE INDEX ON code_symbols(file_id);
CREATE INDEX ON code_symbols USING gin (to_tsvector('simple', qualified_name));

CREATE TYPE rel_kind AS ENUM ('calls','imports','inherits','implements','references','depends_on');

CREATE TABLE code_relationships (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  revision_id     UUID NOT NULL REFERENCES repository_revisions(id) ON DELETE CASCADE,
  from_symbol_id  UUID NOT NULL REFERENCES code_symbols(id) ON DELETE CASCADE,
  to_symbol_id    UUID NOT NULL REFERENCES code_symbols(id) ON DELETE CASCADE,
  kind            rel_kind NOT NULL
);
CREATE INDEX ON code_relationships(tenant_id, revision_id);
CREATE INDEX ON code_relationships(from_symbol_id);
CREATE INDEX ON code_relationships(to_symbol_id);

CREATE TABLE dependencies (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  revision_id     UUID NOT NULL REFERENCES repository_revisions(id) ON DELETE CASCADE,
  ecosystem       TEXT NOT NULL,              -- npm, pypi, maven, go, cargo, ...
  name            TEXT NOT NULL,
  version_spec    TEXT,
  resolved_version TEXT,
  file_path       TEXT,
  UNIQUE (revision_id, ecosystem, name)
);
CREATE INDEX ON dependencies(tenant_id, name);
```

## Testing

```sql
CREATE TABLE test_suites (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  repository_id   UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
  framework       TEXT NOT NULL,
  path            TEXT NOT NULL
);

CREATE TABLE tests (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  suite_id        UUID NOT NULL REFERENCES test_suites(id) ON DELETE CASCADE,
  node_id         TEXT NOT NULL,
  file_path       TEXT NOT NULL,
  UNIQUE (suite_id, node_id)
);

CREATE TYPE run_state AS ENUM ('queued','running','completed','failed','cancelled','timed_out');
CREATE TABLE test_runs (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  repository_id   UUID NOT NULL,
  revision_id     UUID NOT NULL,
  selector        JSONB NOT NULL,
  state           run_state NOT NULL,
  started_at      TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ,
  passed          INT,
  failed          INT,
  skipped         INT,
  wall_ms         INT
);
CREATE INDEX ON test_runs(tenant_id, repository_id);

CREATE TYPE test_outcome AS ENUM ('passed','failed','error','skipped','xfail','xpass');
CREATE TABLE test_results (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  test_run_id     UUID NOT NULL REFERENCES test_runs(id) ON DELETE CASCADE,
  test_id         UUID NOT NULL REFERENCES tests(id),
  outcome         test_outcome NOT NULL,
  duration_ms     INT,
  message         TEXT,
  stack           TEXT
);
CREATE INDEX ON test_results(test_run_id);

CREATE TABLE coverage_records (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  test_run_id     UUID NOT NULL REFERENCES test_runs(id) ON DELETE CASCADE,
  file_id         UUID NOT NULL REFERENCES repository_files(id),
  lines_total     INT,
  lines_covered   INT,
  branches_total  INT,
  branches_covered INT
);
```

## Runtime

```sql
CREATE TABLE services (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  name            TEXT NOT NULL,
  language        TEXT,
  UNIQUE (project_id, name)
);

CREATE TABLE telemetry_sources (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL,
  kind            TEXT NOT NULL,          -- otlp, custom
  endpoint        TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE incidents (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  service_id      UUID REFERENCES services(id),
  title           TEXT NOT NULL,
  detected_at     TIMESTAMPTZ NOT NULL,
  severity        SMALLINT,
  revision_id     UUID REFERENCES repository_revisions(id),
  status          TEXT NOT NULL,          -- open, investigating, resolved, duplicate
  summary         TEXT
);
CREATE INDEX ON incidents(tenant_id, project_id);

-- Non-duplicative references to external telemetry
CREATE TABLE log_references    (id UUID PRIMARY KEY, tenant_id UUID NOT NULL, incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE, source_id UUID, ptr TEXT NOT NULL, observed_at TIMESTAMPTZ NOT NULL);
CREATE TABLE trace_references  (id UUID PRIMARY KEY, tenant_id UUID NOT NULL, incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE, source_id UUID, ptr TEXT NOT NULL, observed_at TIMESTAMPTZ NOT NULL);
CREATE TABLE metric_references (id UUID PRIMARY KEY, tenant_id UUID NOT NULL, incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE, source_id UUID, ptr TEXT NOT NULL, observed_at TIMESTAMPTZ NOT NULL);

CREATE TABLE incident_events (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  incident_id     UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  at              TIMESTAMPTZ NOT NULL,
  kind            TEXT NOT NULL,         -- commit, test, log, trace, action
  payload         JSONB NOT NULL
);
CREATE INDEX ON incident_events(incident_id, at);
```

## Investigation

```sql
CREATE TYPE confidence AS ENUM ('low','medium','high');

CREATE TABLE investigations (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  incident_id     UUID REFERENCES incidents(id),
  opened_by       UUID REFERENCES users(id),
  opened_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  status          TEXT NOT NULL,
  title           TEXT NOT NULL
);

CREATE TABLE hypotheses (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  rank            SMALLINT NOT NULL,
  description     TEXT NOT NULL,
  affected        JSONB NOT NULL,           -- component refs
  conf            confidence NOT NULL
);
CREATE INDEX ON hypotheses(investigation_id, rank);

CREATE TABLE evidence (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  hypothesis_id   UUID REFERENCES hypotheses(id),
  kind            TEXT NOT NULL,            -- source, commit, log, trace, test, memory
  stance          TEXT NOT NULL,            -- supports, contradicts, neutral
  ptr             JSONB NOT NULL,
  observed_at     TIMESTAMPTZ
);

CREATE TABLE findings (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  summary         TEXT NOT NULL,
  category        TEXT,
  closed_at       TIMESTAMPTZ
);

CREATE TABLE investigation_actions (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  actor_id        UUID,
  kind            TEXT NOT NULL,
  payload         JSONB NOT NULL
);
```

## Repair + verification

```sql
CREATE TABLE repair_plans (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  investigation_id UUID NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  summary         TEXT NOT NULL,
  constraints     JSONB NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TYPE candidate_state AS ENUM ('draft','running','ready','rejected','applied','verified_passed','verified_failed','inconclusive','blocked');

CREATE TABLE repair_candidates (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  plan_id         UUID NOT NULL REFERENCES repair_plans(id) ON DELETE CASCADE,
  state           candidate_state NOT NULL,
  worktree_ref    TEXT,
  diff_ref        TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ON repair_candidates(plan_id, state);

CREATE TABLE repair_files (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  candidate_id    UUID NOT NULL REFERENCES repair_candidates(id) ON DELETE CASCADE,
  path            TEXT NOT NULL,
  change          TEXT NOT NULL   -- add, modify, delete
);

CREATE TABLE repair_runs (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  candidate_id    UUID NOT NULL REFERENCES repair_candidates(id) ON DELETE CASCADE,
  started_at      TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ,
  sandbox_profile TEXT NOT NULL,
  cmd_hash        TEXT NOT NULL,
  exit_code       INT,
  outputs_ref     TEXT
);

CREATE TABLE repair_results (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  run_id          UUID NOT NULL REFERENCES repair_runs(id) ON DELETE CASCADE,
  kind            TEXT NOT NULL,       -- tests, static, security, other
  summary         JSONB NOT NULL
);

CREATE TYPE verification_state AS ENUM ('not_started','running','passed','failed','partially_passed','inconclusive','blocked');

CREATE TABLE verification_reports (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  candidate_id    UUID NOT NULL REFERENCES repair_candidates(id) ON DELETE CASCADE,
  state           verification_state NOT NULL,
  summary         JSONB NOT NULL,
  started_at      TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ,
  immutable       BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE approval_records (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  candidate_id    UUID NOT NULL REFERENCES repair_candidates(id) ON DELETE CASCADE,
  approver_id     UUID NOT NULL REFERENCES users(id),
  level           SMALLINT NOT NULL,             -- 4 or 5
  decision        TEXT NOT NULL,                 -- approved, rejected
  reason          TEXT,
  at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

## Security

```sql
CREATE TABLE security_scans (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  repository_id   UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
  revision_id     UUID NOT NULL REFERENCES repository_revisions(id) ON DELETE CASCADE,
  kind            TEXT NOT NULL,   -- semgrep, dep, secret, config, container
  state           scan_state NOT NULL,
  started_at      TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ
);

CREATE TYPE severity AS ENUM ('info','low','medium','high','critical');
CREATE TABLE security_findings (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  scan_id         UUID NOT NULL REFERENCES security_scans(id) ON DELETE CASCADE,
  rule_id         TEXT NOT NULL,
  severity        severity NOT NULL,
  confidence      confidence NOT NULL,
  file_path       TEXT,
  start_line      INT,
  end_line        INT,
  summary         TEXT NOT NULL,
  remediation     TEXT,
  status          TEXT NOT NULL DEFAULT 'open',  -- open, triaged, resolved, false_positive
  fingerprint     TEXT NOT NULL,
  UNIQUE (scan_id, fingerprint)
);
CREATE INDEX ON security_findings(tenant_id, status);

CREATE TABLE vulnerability_records (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  dependency_id   UUID NOT NULL REFERENCES dependencies(id) ON DELETE CASCADE,
  vuln_id         TEXT NOT NULL,         -- CVE/GHSA/OSV id
  severity        severity NOT NULL,
  summary         TEXT,
  fixed_in        TEXT
);
```

## Risk

```sql
CREATE TABLE risk_assessments (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  revision_id     UUID REFERENCES repository_revisions(id),
  computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  model_version   TEXT NOT NULL
);

CREATE TABLE risk_factors (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  assessment_id   UUID NOT NULL REFERENCES risk_assessments(id) ON DELETE CASCADE,
  target_kind     TEXT NOT NULL,      -- file, module, symbol, service
  target_id       UUID NOT NULL,
  factor          TEXT NOT NULL,      -- churn, centrality, defects, coverage, complexity
  value_num       DOUBLE PRECISION NOT NULL,
  weight          DOUBLE PRECISION NOT NULL,
  contribution    DOUBLE PRECISION NOT NULL
);
CREATE INDEX ON risk_factors(assessment_id, target_id);

CREATE TABLE risk_history (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL,
  target_kind     TEXT NOT NULL,
  target_id       UUID NOT NULL,
  at              TIMESTAMPTZ NOT NULL,
  score           DOUBLE PRECISION NOT NULL
);
CREATE INDEX ON risk_history(project_id, target_id, at);
```

## Memory

```sql
CREATE TABLE engineering_memory (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL REFERENCES projects(id),
  kind            TEXT NOT NULL,             -- incident, repair, decision, observation
  title           TEXT NOT NULL,
  body            TEXT NOT NULL,
  refs            JSONB NOT NULL,            -- links to investigations/repairs/revisions
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  tsv             tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || body)) STORED
);
CREATE INDEX ON engineering_memory USING GIN (tsv);
-- Add pgvector column `embedding vector(1024)` only after RQ4-style evaluation.

CREATE TABLE architectural_decisions (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL,
  number          INT NOT NULL,
  title           TEXT NOT NULL,
  status          TEXT NOT NULL,
  body            TEXT NOT NULL,
  UNIQUE (project_id, number)
);

CREATE TABLE incident_history (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL,
  incident_id     UUID NOT NULL REFERENCES incidents(id),
  resolved_at     TIMESTAMPTZ,
  root_cause      TEXT,
  tags            TEXT[]
);

CREATE TABLE repair_history (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID NOT NULL,
  candidate_id    UUID NOT NULL REFERENCES repair_candidates(id),
  outcome         TEXT NOT NULL,
  landed_at       TIMESTAMPTZ
);
```

## Platform

```sql
CREATE TABLE jobs (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  project_id      UUID,
  kind            TEXT NOT NULL,
  state           scan_state NOT NULL,
  attempt         SMALLINT NOT NULL DEFAULT 0,
  idempotency_key TEXT,
  inputs          JSONB NOT NULL,
  outputs_ref     TEXT,
  correlation_id  TEXT NOT NULL,
  started_at      TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ,
  duration_ms     INT,
  error           JSONB,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX ON jobs(tenant_id, kind, state);

CREATE TABLE job_events (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  job_id          UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  kind            TEXT NOT NULL,          -- state_change, progress, log_line
  payload         JSONB NOT NULL
);
CREATE INDEX ON job_events(job_id, at);

CREATE TABLE agent_instances (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  name            TEXT NOT NULL,
  cert_fingerprint TEXT NOT NULL,
  last_seen_at    TIMESTAMPTZ,
  revoked_at      TIMESTAMPTZ
);

CREATE TABLE audit_logs (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  actor_id        UUID,
  action          TEXT NOT NULL,
  target_kind     TEXT,
  target_id       UUID,
  at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  correlation_id  TEXT,
  payload         JSONB NOT NULL
);
CREATE INDEX ON audit_logs(tenant_id, at DESC);

CREATE TABLE integrations (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  kind            TEXT NOT NULL,          -- github, otel, slack (future)
  config          JSONB NOT NULL,
  installed_by    UUID REFERENCES users(id),
  installed_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE notifications (
  id              UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  user_id         UUID NOT NULL REFERENCES users(id),
  kind            TEXT NOT NULL,
  payload         JSONB NOT NULL,
  read_at         TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```
