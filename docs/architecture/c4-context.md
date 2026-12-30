# C4 — System context

**Status:** Phase 2 draft.

Who touches RIZALO and what sits around it.

```mermaid
flowchart LR
    subgraph People
        U[End user<br/>student / dev / engineer]
        A[Org admin]
    end

    subgraph External
        GH[(GitHub<br/>repos, Actions)]
        OTel[(OpenTelemetry-compatible<br/>sources)]
        LLM[(AI provider<br/>Anthropic primary)]
        SEMGREP[(Semgrep rules)]
        OSV[(OSV / GHSA<br/>vuln databases)]
    end

    subgraph RIZALO
        R[RIZALO Platform]
    end

    LA[Local Execution Agent<br/>on user's machine]

    U -->|browser<br/>HTTPS| R
    A -->|browser<br/>HTTPS| R
    R -->|GitHub App<br/>read-only default| GH
    R -->|OTLP ingest<br/>optional| OTel
    R -->|AI adapter| LLM
    R -->|rules| SEMGREP
    R -->|vuln lookup| OSV
    R <-->|mTLS,<br/>scoped jobs| LA
    LA -->|read local repos| LocalFS[(Local filesystem)]
```

## External actors

| Actor | Protocol | Scope | Notes |
| --- | --- | --- | --- |
| End user | HTTPS (web) | per-tenant | 4 personas; see `docs/product/personas.md`. |
| Org admin | HTTPS (web) | tenant-wide | Elevated role; RBAC enforced server-side. |
| GitHub | HTTPS via GitHub App | per-install, read-only default | Read code + issues + Actions status. **No write/push on default install.** |
| OpenTelemetry source | OTLP/HTTP or OTLP/gRPC | project | Optional; traces/metrics/logs. |
| AI provider | HTTPS | job-scoped | Anthropic primary; adapter is provider-neutral. |
| Semgrep rules | file/HTTPS | n/a | Rulepack fetched and pinned. |
| OSV / GHSA | HTTPS | n/a | Vulnerability lookup. |
| Local Execution Agent | WebSocket over mTLS | project | Trusted but scoped. See `local-agent-protocol.md`. |

## Trust boundaries

1. **Browser ↔ Platform** — session tokens; CSRF-safe mutations.
2. **Platform ↔ GitHub** — App-scoped tokens; repo-level allowlist per installation.
3. **Platform ↔ Local Agent** — mTLS; project-scoped short-lived tokens.
4. **Platform ↔ Sandbox** — the sandbox is *inside* the platform's infrastructure but holds **untrusted** code; see `sandbox.md`.
5. **Platform ↔ AI provider** — outbound only; no inbound from provider.

## What RIZALO never does at this boundary

- Does not push to GitHub, merge, deploy, or rollback on its own at any level. L5 actions are initiated by a human.
- Does not run untrusted repo code on the host machine or inside the platform's trusted services.
- Does not share data across tenants.
- Does not expose secret values in any outbound payload, UI, or log.
