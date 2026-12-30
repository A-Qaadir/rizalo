# Autonomy policy — L0 to L5

**Status:** Phase 2 draft. Formalises CLAUDE.md §4.

## Levels

| Level | Name | Allowed | Who approves |
| --- | --- | --- | --- |
| L0 | Observe | Read repo, read approved telemetry, display info. | n/a (default on) |
| L1 | Analyse | Investigate, hypothesise, recommend. | n/a (default on) |
| L2 | Generate | Generate tests / candidate patches **inside sandbox only**. | Developer role (opt-in per project) |
| L3 | Verify | Execute approved sandbox jobs. | Developer role |
| L4 | Propose integration | Open branch / PR for human review. | Developer role + autonomy ≥ L4 |
| L5 | Production | Merge, deploy, roll back. | **Explicit human approval per action.** Reviewer/Owner role. |

## Enforcement

- **Backend.** `core/authz/autonomy.py` evaluates `(project.autonomy_max, user_role, operation_level)` on every call. L4/L5 ops require an explicit `ApprovalRecord` referenced in the request.
- **UI.** Controls show the autonomy level they would exercise. Controls above `project.autonomy_max` are disabled with an explanation.
- **Audit.** Every L4/L5 action writes an `AuditLog` row plus an `ApprovalRecord` naming the approver, the artifact (candidate id / commit sha), and the rationale.

## Default stance per deployment variant

| Variant | Default `autonomy_max` |
| --- | --- |
| Local dev personal workspace | L3 |
| Self-hosted team workspace | L2 |
| Cloud control plane team workspace | L2 |
| Hybrid control plane | L2 |

Organizations may raise it per-project up to L4. **L5 is never a project-level default; it is always per-action.**

## No autonomy shortcuts

- There is no "enable L5 for 24 hours" toggle.
- There is no "bulk approve" button that approves future unseen candidates.
- An approval record covers exactly the artifact it names at the time it names.

## Revocation

- Admins may lower `autonomy_max` at any time; pending proposals above the new ceiling are paused (not auto-rejected).
- Agent installations can be revoked instantly, which also invalidates in-flight job tokens.

## Interaction with research mode

- Benchmark runs (Phase 7) operate at L3 only. The benchmark harness never opens PRs, merges, or deploys.
