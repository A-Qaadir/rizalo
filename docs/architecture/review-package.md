# Phase 2 — Architecture review package

This file bundles the Phase 2 outputs so a reviewer has a single entry point. Reading in order gives the complete picture.

## 1. Product basis (recap from Phase 1)
- [PRD](../product/prd.md)
- [SRS](../product/srs.md)
- [Personas](../product/personas.md)

## 2. Architecture
- [C4 — Context](./c4-context.md)
- [C4 — Containers](./c4-container.md)
- [C4 — Components per module (A–L)](./c4-components.md)
- [Frontend structure](./frontend-structure.md)
- [Backend structure](./backend-structure.md)
- [Worker architecture](./worker-architecture.md)
- [AI adapter contract](./ai-adapter.md)
- [Local Agent protocol](./local-agent-protocol.md)
- [Sandbox summary](./sandbox.md)

## 3. Data
- [ER diagram](../database/er-diagram.md)
- [Schema v0 (normative DDL)](../database/schema-v0.md)
- [Tenancy](../database/tenancy.md)
- [Migrations](../database/migrations.md)
- [Retention](../database/retention.md)

## 4. API
- [Conventions](../api/conventions.md)
- [OpenAPI 3.1 skeleton](../api/openapi.yaml)

## 5. Security
- [Threat model (STRIDE + prompt-injection + sandbox-escape + multi-tenant)](../security/threat-model.md)
- [Autonomy policy (L0–L5)](../security/autonomy-policy.md)
- [Sandbox design](../security/sandbox-design.md)
- [Prompt-injection policy](../security/prompt-injection.md)

## 6. Workflows (sequence diagrams)
1. [Onboarding](../workflows/1-onboarding.md)
2. [Investigation](../workflows/2-investigation.md)
3. [Repair + independent verification](../workflows/3-repair.md)
4. [Change-impact analysis](../workflows/4-change-impact.md)
5. [Security analysis](../workflows/5-security.md)
6. [Engineering memory](../workflows/6-memory.md)
7. [Release readiness](../workflows/7-release.md)

## 7. Decisions (ADRs accepted in Phase 2)
- [ADR-0001 — Initial stack](../architecture-decisions/ADR-0001-initial-stack.md)
- [ADR-0002 — Sandbox mechanism](../architecture-decisions/ADR-0002-sandbox-mechanism.md)
- [ADR-0003 — Graph store switchover criteria](../architecture-decisions/ADR-0003-graph-store-switch-criteria.md)
- [ADR-0004 — Memory retrieval](../architecture-decisions/ADR-0004-memory-retrieval.md)
- [ADR-0005 — Local Agent transport](../architecture-decisions/ADR-0005-local-agent-transport.md)
- [ADR-0006 — Licensing (proposed, deferred)](../architecture-decisions/ADR-0006-licensing.md)

## 8. What this package does *not* decide

- Specific choice of chart library for the dashboards (Phase 3 design).
- Specific job queue (arq vs. rq) — pinned in Phase 4 after a quick bench.
- Final licence (ADR-0006 proposed; decision at pre-Phase-8 review).
- Any non-local deployment target (Phase 4+ work).

## 9. Reviewer checklist

- [ ] Every module A–L has a container + component diagram and owns a bounded set of tables.
- [ ] Every requirement in [SRS](../product/srs.md) has a home in a module or an infrastructure concern.
- [ ] Autonomy levels L0–L5 are enforceable *in code*, not only in the UI.
- [ ] The threat model covers: cross-tenant leak, sandbox escape, prompt injection, supply chain.
- [ ] No module requires an action RIZALO claims it will never do (push/merge/deploy/rollback).
- [ ] No diagram shows RIZALO calling a provider that is not registered in the AI adapter.
- [ ] The ER diagram and schema v0 agree; where they diverge, schema v0 wins.
- [ ] OpenAPI paths respect the conventions doc.

## 10. Approval

Approval of this package is the **Phase 2 gate** per `CLAUDE.md` §3. After approval, Phase 3 (design system + frontend foundation) and Phase 4 (backend foundation) proceed one session at a time.
