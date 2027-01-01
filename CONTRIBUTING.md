# Contributing to RIZALO

Thank you for considering a contribution. RIZALO values small, reviewable changes over sweeping ones — and the shape of every PR here reflects that.

## TL;DR

- One decision per PR. One feature per PR.
- Tests run against **real** Postgres 16 + Redis 7 (no mocks for the data path).
- The security sweep must stay at **0 findings**.
- Any load-bearing technical decision gets an ADR in [`docs/architecture-decisions/`](docs/architecture-decisions/).
- Work with the phase. If your change fits a later phase, open an issue first to discuss scope.

## Development setup

```bash
git clone https://github.com/A-Qaadir/rizalo.git
cd rizalo

docker compose -f infrastructure/compose/docker-compose.yml up -d

cd backend
python -m venv .venv && . .venv/Scripts/activate   # or ./bin/activate on mac/linux
pip install -e .[dev]

export DATABASE_URL="postgresql+psycopg://rizalo:rizalo@localhost:5432/rizalo"
export REDIS_URL="redis://localhost:6379/0"
export ENVIRONMENT=local
alembic upgrade head
```

Verify before you start changing things:

```bash
pytest -q                                                              # 217 passing, 2 skipped
python scripts/security_sweep.py .. --baseline ../.security-sweep-baseline.json  # 0 findings
ruff check .                                                           # no lint errors
```

If any of those fail on `main`, open an issue before anything else.

## The PR shape that gets merged here

Look at any of the merged PRs in [Phase 7–9](https://github.com/A-Qaadir/rizalo/pulls?q=is%3Apr+is%3Amerged+sort%3Acreated-desc) and you will see the same shape:

1. **Summary**: one paragraph. What changed, why, what trade-off was accepted.
2. **What shipped**: a small table of files / modules touched and what each does.
3. **Design notes** for anything non-obvious — especially rejected alternatives.
4. **Tests**: every new test named, each with one line on what it guards against.
5. **Results**: the actual output of `pytest`, the sweep, and anything else you ran.
6. **Test plan**: what a reviewer should run to convince themselves.
7. **Next**: the follow-up PR that this one makes possible.

Copy the shape. Fill in your own content. The PR template ([`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md)) gives you the skeleton.

## Making a change

### 1. Pick the scope honestly

One PR should carry one decision. Some signs your PR is too wide:

- You touched more than ~6 files and the diff is more than ~300 lines.
- The tests you added cover more than one feature.
- You find yourself writing "and also…" in the summary.
- You needed two new ADRs.

When in doubt, split. A two-PR stack is easier to review and easier to roll back than a single wide change.

### 2. Write the test first, against real services

Tests for anything that touches Postgres or Redis use the real services via Docker. No data-path mocks — the ADR-0004 search path, the rate-limit `INCR` path, and the cross-tenant isolation guards all need actual servers to mean anything.

`tests/conftest.py` gives you fixtures; copy one from an existing test if you're not sure which to use.

### 3. Add an ADR for any load-bearing decision

"Load-bearing" means: if a future reader asks *why this and not that?*, the answer is not obvious from the code. New storage engines, new auth mechanisms, new deployment shapes, fail-open vs fail-closed choices — all load-bearing.

Format: see [`docs/architecture-decisions/README.md`](docs/architecture-decisions/README.md). Numbering is sequential; the next free number is one past the highest existing file.

### 4. Security sweep must stay clean

```bash
python backend/scripts/security_sweep.py . --baseline .security-sweep-baseline.json
```

Must report **0 findings**. If your change would add a deliberate placeholder secret (e.g. an `.env.example` entry, a test fixture), add the file to `.security-sweep-baseline.json` — but that is a conscious act and a reviewer will ask why.

### 5. Commit and PR

Attribution footers for AI-assistant contributions are defined in [`CLAUDE.md` §10](CLAUDE.md). Human commits need no special footer.

```bash
git checkout -b <short-descriptive-branch-name>
git add -A
git commit -m "<type>: <short description>"          # See existing commits for style
git push -u origin <branch-name>
gh pr create --fill                                  # Uses PR template
```

## Issue-to-PR flow

- **Bug?** File an issue with the `bug` template. Reproducer beats description. A failing test case is the gold standard.
- **Feature idea?** File an issue with the `feature` template. We'll discuss scope and which phase it belongs to before code moves.
- **Security?** Do **not** file an issue. Follow [`SECURITY.md`](SECURITY.md).

## Code review expectations

- Reviewers respond within 2 business days. If a PR sits longer, ping with a gentle nudge.
- A PR with failing CI will not be reviewed — fix CI first.
- Disagreements about approach are settled by writing a follow-up ADR, not a thread.

## Definition of Done

From [`CLAUDE.md` §7](CLAUDE.md), unchanged:

1. Acceptance criteria written.
2. Frontend works end-to-end (where applicable).
3. Backend works end-to-end.
4. Data persists correctly.
5. Permissions enforced server-side.
6. Loading / error / empty / success / denied states implemented (where applicable).
7. Automated tests cover the happy path and at least one failure path.
8. Structured logs emitted.
9. Documentation updated.
10. A reproducible verification command exists.

Repair features additionally require isolated execution, visible diff, reproducible commands, test results, security checks, independent verification, approval enforcement, and recorded limitations.

## Code of conduct

Be kind. Assume good faith. Disagree with ideas, not with people. The project is small; there is no formal CoC document yet — one will land before v1.0.

## License

By contributing, you agree that your contributions will be licensed under the same terms as the project ([`LICENSE`](LICENSE)).
