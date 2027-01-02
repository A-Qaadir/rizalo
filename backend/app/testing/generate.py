"""Phase 10a — test-proposal generation from an Investigation.

Given an investigation with a failing TestResult, produce one or more
TestProposal rows: candidate test files the platform suggests adding
to either reproduce the bug more directly or guard the fix as a
regression test.

Two backends, same shape:

  HeuristicTestGenerator   always available, deterministic, offline.
                           Reads the failing test's file + message,
                           emits a pytest skeleton that pins the
                           exact assertion or exception the
                           investigation flagged.
  AITestGenerator          (next PR) calls the AIAdapter with the
                           failing test + hypothesis + a small source
                           slice, asks for a schema-validated reply.

Both produce the SAME dataclass so the caller is indifferent to the
source, exactly like app/testing/investigate.py does for hypotheses.

The generator does NOT write the test to disk or commit anything.
Persisting a TestProposal to the DB is the router's job; applying it
to a repo is a separate consent step (Autonomy L4 per CLAUDE.md §4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.models.testing import Hypothesis, Investigation, TestResult


@dataclass(frozen=True)
class TestProposalData:
    """Plain-data shape returned by generators. Persistence (to the
    TestProposal ORM) is a separate step, so generators stay pure."""

    source: str  # "heuristic" | "ai"
    summary: str
    rationale: str
    file_path: str
    test_name: str
    code: str
    covers_hypothesis_ids: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Heuristic


_SLUG_RE = re.compile(r"[^a-zA-Z0-9]+")


def _slugify(text: str, max_len: int = 48) -> str:
    """Turn a free-form label into a valid Python identifier suffix."""
    slug = _SLUG_RE.sub("_", text.strip()).lower().strip("_")
    if not slug:
        slug = "failure"
    return slug[:max_len].rstrip("_") or "failure"


def _proposed_test_path(original_file: str) -> str:
    """Derive a sibling test path for the proposed regression test.

    If the failing test is at `tests/test_auth.py`, the proposal lives
    in `tests/test_auth_regression.py` so a reviewer sees it as a
    clearly-scoped addition. For a non-`tests/…` path we fall back to
    `tests/test_<stem>_regression.py`.
    """
    p = PurePosixPath(original_file.replace("\\", "/"))
    stem = p.stem
    if stem.startswith("test_"):
        new_stem = f"{stem}_regression"
    else:
        new_stem = f"test_{stem}_regression"
    # Always land under tests/ — never overwrite a non-test file.
    return f"tests/{new_stem}.py"


def _render_code(
    *,
    test_name: str,
    failing_test: str,
    failing_message: str,
    failing_file: str,
    failing_line: int | None,
    top_hypothesis: Hypothesis | None,
) -> str:
    """Emit a pytest test file. The body is a clearly-marked TODO: we
    refuse to fabricate the assertion. A reviewer sees exactly what
    the platform observed and fills in the reproduction."""
    hyp_line = (
        f"# Top hypothesis: {top_hypothesis.summary}"
        if top_hypothesis is not None
        else "# No ranked hypothesis yet."
    )
    line_hint = f" (line {failing_line})" if failing_line else ""
    # Normalise the traceback message for a Python source literal —
    # never let a quote or newline break the generated file.
    safe_message = failing_message.replace('"""', '\\"\\"\\"')

    return f'''"""Auto-generated regression test proposal (heuristic).

This file was proposed by RIZALO's test-proposal engine in response to
a failing test. It is NOT committed automatically. A human reviews the
proposal, edits the TODO, and decides whether to add it.

Original failing test:  {failing_test}
Original test file:     {failing_file}{line_hint}
"""

import pytest


{hyp_line}


@pytest.mark.regression
def {test_name}():
    """Reproduce the failure directly so a fix is provably covered.

    Observed failure message:
      {safe_message[:200]}

    TODO(reviewer): pin the inputs that reproduced the bug. The
    heuristic generator deliberately does NOT invent assertions; it
    scaffolds the test and names the thing to verify.
    """
    pytest.fail("Proposal: fill in the reproduction, then remove this fail().")
'''


class HeuristicTestGenerator:
    """Pure function disguised as a class for symmetry with the
    (future) AITestGenerator. Given an Investigation, produce ONE
    TestProposalData — a focused regression test scaffold pinned to
    the failing test's file + top hypothesis."""

    def generate(
        self,
        *,
        investigation: Investigation,
        test_result: TestResult,
    ) -> TestProposalData:
        top = investigation.hypotheses[0] if investigation.hypotheses else None

        failing_test = f"{test_result.classname}::{test_result.name}".strip(":")
        if not failing_test.strip(":"):
            failing_test = test_result.name or "unknown_test"

        # The test function name is derived from the failing test's
        # own name + a short slug of the top hypothesis (or "failure"
        # when no hypothesis exists). Bounded length.
        hyp_slug = _slugify(top.summary, max_len=32) if top else "failure"
        base = _slugify(test_result.name or "regression", max_len=48)
        test_name = f"test_regression_{base}_{hyp_slug}"[:200]

        file_path = _proposed_test_path(test_result.file or "unknown.py")

        code = _render_code(
            test_name=test_name,
            failing_test=failing_test,
            failing_message=test_result.message or "",
            failing_file=test_result.file or "unknown.py",
            failing_line=test_result.line,
            top_hypothesis=top,
        )

        summary = (
            f"Regression test for {failing_test}"
            if top is None
            else f"Regression test: {top.summary[:400]}"
        )

        if top is not None:
            rationale = (
                f"The investigation's top-ranked hypothesis was: "
                f"{top.summary}\n\n"
                f"A focused regression test pinned to that hypothesis makes "
                f"the fix provably covered and guards against the bug "
                f"recurring. The test scaffold deliberately leaves the "
                f"assertion as a TODO — the heuristic generator does not "
                f"invent facts about how the failure reproduces."
            )
        else:
            rationale = (
                "The investigation produced no ranked hypothesis, so the "
                "scaffold pins the failing test's file and leaves the "
                "reproduction to the reviewer. Still useful: creating the "
                "file shortens the path from 'something broke' to 'a new "
                "regression test exists and can be filled in'."
            )

        return TestProposalData(
            source="heuristic",
            summary=summary[:512],
            rationale=rationale,
            file_path=file_path,
            test_name=test_name,
            code=code,
            covers_hypothesis_ids=[str(top.id)] if top is not None else [],
        )
