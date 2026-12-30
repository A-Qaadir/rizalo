# RIZALO

**Self-Testing and Self-Healing Software Intelligence Platform**

RIZALO understands software repositories, analyses their architecture, monitors runtime behaviour, investigates failures, generates tests, proposes repairs, and independently verifies those repairs in isolated environments — with evidence shown at every step and humans in control of consequential actions.

> Status: **Phase 0 — Foundation.** No feature code yet. See [`PROJECT_STATUS.md`](./PROJECT_STATUS.md) and [`MILESTONES.md`](./MILESTONES.md).

## Why

Most AI coding tools stop at "here's a suggestion." RIZALO's north star is different:

> RIZALO must not merely suggest that software has been fixed. It must demonstrate what it changed, what it tested, what evidence supports the result, and what remains uncertain.

## What's in the box (planned)

- **Project Brain** — repo intelligence: structure, symbols, dependencies, architecture.
- **Software Intelligence Graph** — interactive graph of real extracted entities.
- **Testing Intelligence** — discovery, execution, AI-assisted generation, coverage, flake detection, change-impact-based selection.
- **Runtime Intelligence** — OpenTelemetry-compatible ingestion, correlated to revisions.
- **Investigation Engine** — hypotheses with ranked evidence.
- **Autonomous Repair Engine** — sandboxed candidate patches, never pushed without approval.
- **Independent Verification Engine** — logically separate from patch generation.
- **Security Intelligence** — Semgrep, dependency scanning, secret detection.
- **Predictive Risk Intelligence** — explainable heuristics first.
- **Engineering Memory** — project-scoped, auditable, searchable.
- **Release Guardian** — CI/CD-aware readiness checks.
- **Developer Copilot + Learning Mode** — repo-grounded answers with source references.

## Repository layout

See [`docs/architecture/repo-structure.md`](./docs/architecture/repo-structure.md).

## Documentation

- [`docs/product/master-spec.md`](./docs/product/master-spec.md) — the canonical product spec.
- [`docs/architecture/`](./docs/architecture/) — C4, DB, API, sandbox, AI adapter.
- [`docs/security/`](./docs/security/) — threat model and autonomy policy.
- [`research/`](./research/) — literature review, competitive analysis, RQs, datasets, results.
- [`CLAUDE.md`](./CLAUDE.md) — durable instructions for AI assistants working here.

## Autonomy stance (default)

| Level | What the platform does |
| --- | --- |
| L0–L3 | Observe, analyse, generate candidates, verify in sandbox. |
| L4 | Propose branches / PRs for human review. |
| L5 | Merge / deploy / rollback — **explicit human approval every time**. |

See [`docs/security/autonomy-policy.md`](./docs/security/autonomy-policy.md).

## License

TBD — placeholder in [`LICENSE`](./LICENSE). Final choice is an open research/engineering decision to be settled before the public repo is opened.
