# Workflow 5 — Security analysis

```mermaid
sequenceDiagram
    participant SCAN as Scan worker
    participant SEC as Security scanner worker
    participant SBX as Sandbox
    participant NORM as Finding normalizer
    participant PG as PostgreSQL
    participant FE as Frontend

    SCAN->>SEC: start scans at revision
    SEC->>SBX: run Semgrep (pinned rulepack)
    SEC->>SBX: run dependency scan (OSV lookup)
    SEC->>SBX: run secret scan (gitleaks)
    SEC->>SBX: run config/IaC scan
    SBX-->>SEC: raw findings
    SEC->>NORM: normalize + dedupe + severity / confidence
    NORM->>PG: upsert security_scans + security_findings + vulnerability_records
    PG-->>FE: Security Centre view
```

**Exit criterion:** findings carry: id, severity, confidence, redacted evidence snippet, description, impact, remediation, status, history. Secret values never leave the scanner.
