# RIZALO — Personas

**Status:** Draft — Phase 1, M1.3
**Date:** 2026-12-30

Four personas drive RIZALO's design. They are archetypes, not real individuals; details are illustrative.

Each persona includes: context, goals, pains, success criteria, representative scenarios, non-goals (what *they* will **not** use RIZALO for).

---

## P1 — Sara, the student (Learning Mode primary)

**Context.** Second-year CS student taking a software engineering elective. Has Python basics and has written a few small web apps. First time facing a mid-size unfamiliar open-source repo for a class project.

**Goals.**
- Understand what a repo *is* and how its parts connect.
- Find where a bug happens and why.
- Learn testing by seeing how real tests are written.
- Receive explanations that don't assume senior-engineer vocabulary.

**Pains.**
- Opens a 10-file repo, doesn't know where to start.
- Reads a stack trace that looks like line noise.
- AI chat tools give answers that sound confident but don't match the actual code in front of her.

**Success criteria.**
- Within 10 minutes of connecting a repo, she can describe its structure in her own words.
- She can point to a failing test and explain, grounded in the source, why it fails.
- Terminology she doesn't know is explained inline, not via a new tab search.

**Representative scenarios.**
- *Onboarding her class's starter repo.* She connects it, reads the Learning-Mode overview, and identifies where authentication is implemented with direct source links.
- *First failing test.* She selects the test; RIZALO walks her through the assertion, the code path, and the likely cause with plain-language commentary.

**Non-goals for Sara.**
- Autonomous repair. She wants to *learn*, not have patches handed to her.
- Production incidents. She has none.
- Admin features. She owns a personal workspace.

---

## P2 — Mo, the individual developer (Learning + Engineering Mode)

**Context.** Freelance full-stack developer. Maintains ~10 personal projects and 3 client codebases. Works alone or with one collaborator. Uses GitHub Actions for CI and ships to small cloud deployments.

**Goals.**
- Keep personal projects maintainable despite long gaps between coding sessions.
- Generate baseline tests for legacy code she's inherited from clients.
- Catch regressions before shipping.
- Get AI patch suggestions she can *trust* — with evidence — not another "looks right" diff.

**Pains.**
- Returns to a repo after six months, remembers nothing.
- Tests exist but coverage drifted; no baseline she can trust.
- AI assistants propose fixes without running them; she has been burned.

**Success criteria.**
- Project Brain gives her a fast recap of a dormant repo.
- Candidate repairs come with a verification report and a visible diff; she decides.
- Her CI integrates with Release Guardian without her writing glue code.

**Representative scenarios.**
- *Return to a 9-month-old project.* Connect → Brain overview → "what changed since my last branch" → test selection on the delta → confident push.
- *Inherited client codebase.* Generate a baseline test suite; RIZALO explains why each test was selected and shows which lines each test exercises.
- *Risky refactor.* Open an investigation on the change, review the dependency impact, run selected tests, approve.

**Non-goals for Mo.**
- Team RBAC and multi-tenant admin.
- Formal release approval chains.

---

## P3 — Priya, the professional engineer (Engineering Mode primary)

**Context.** Senior backend engineer at a ~200-engineer SaaS. Six years of experience. On-call rotation. Services in Python + Go. Uses Datadog for observability, Semgrep for security, GitHub for PRs and Actions.

**Goals.**
- Investigate production incidents in a single tool instead of five.
- Verify AI-generated patches before they go anywhere near `main`.
- Reduce the time she spends tracing a failing test through unfamiliar service code.
- Keep her team's engineering memory alive when colleagues rotate off a service.

**Pains.**
- Incident investigations switch between logs, traces, PRs, Slack, and Google Docs. Evidence is lost.
- AI tools write passing-looking code that fails under concurrent load.
- Risk decisions are made on folklore. New engineers have no on-ramp.

**Success criteria.**
- One place for an investigation with evidence anchored to revisions.
- Repair candidates she approves land as PRs with a full verification report in the description.
- She can retrieve prior incidents that resemble the current one, with the resolution path.
- Autonomy stops at L4. She approves L5.

**Representative scenarios.**
- *2 a.m. page.* Imports the exception → RIZALO ranks hypotheses → she chooses one → sandboxed repair + independent verification → opens a PR for review → merges in the morning.
- *Pre-release check.* Release Guardian scorecard shows a risk spike in a service that just accepted a big dependency update. She drills in; the chain-of-reasoning is visible.
- *Flaky test hunt.* Historical view shows which tests have flaked, when, and how they correlate with infra incidents.

**Non-goals for Priya.**
- Beginner-level explanations in every answer. Engineering Mode is terse by default.
- Any pretense that a passing test proves correctness. She wants to see what was *not* verified.

---

## P4 — Dev, the engineering lead / organization admin (Admin + Engineering)

**Context.** Engineering manager of a 25-engineer platform group. Owns engineering quality, release discipline, and compliance posture. Reports to a VP Engineering. Chairs the architecture council.

**Goals.**
- Enforce autonomy policy across teams: no autonomous production actions, verified repairs only.
- Monitor engineering quality trends (coverage, security findings, risk) over time per project.
- Keep auditors happy: who approved what, when, with what evidence.
- Manage integrations and credential scopes centrally.

**Pains.**
- "AI commits" showing up in PR history without a clear chain of custody.
- Risk reports on quarterly slide decks that nobody can trace back to measurements.
- Pager fatigue from brittle CI and brittle services.

**Success criteria.**
- RBAC and autonomy policy enforced in the backend and shown in the audit log.
- Trend dashboards (coverage, security, risk, incidents) per project and per team.
- Repair arena results and verification reports attached to PRs automatically.
- An auditor can reconstruct, from RIZALO alone, who approved a production change and on what evidence.

**Representative scenarios.**
- *Quarterly review.* Pull per-project trend lines, filter by severity, export the audit log slice to compliance.
- *New-hire access.* Grants Reviewer role; the frontend hides restricted actions and the backend refuses them if the UI ever lies.
- *Policy drift.* Bulk-set autonomy to L3 across a sensitive workspace; UI flags any outstanding L4 proposals.

**Non-goals for Dev.**
- Day-to-day coding.
- Running benchmarks personally; wants the summary.

---

## Cross-persona requirements synthesis

Where personas pull in different directions:

| Tension | Resolution |
| --- | --- |
| Sara wants verbose explanations; Priya wants terse facts. | Two modes: Learning Mode is verbose by default; Engineering Mode is terse. Both share the same underlying evidence. |
| Mo wants speed; Dev wants audit. | Audit log is always on, always structured, never in the hot path. |
| Mo doesn't want RBAC friction; Dev needs it strict. | Personal workspaces have a single-user "Owner-only" shortcut; team workspaces always enforce RBAC. |
| Sara wants AI to do more; Priya wants AI to do less unsupervised. | Autonomy is a policy knob, not a hidden toggle; default is conservative. |
