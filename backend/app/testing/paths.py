"""Shared path predicates used by both the repair/verify module and the
change-impact selector. Lives in its own module to keep the import
graph free of cycles."""

from __future__ import annotations


def is_test_path(rel: str) -> bool:
    """A path that pytest treats as a test file, by convention.

    Used in two places that must agree:
      - verify.py refuses patches that touch one (golden rule).
      - impact.py selects one as a runnable test in test-selection.
    """
    p = rel.replace("\\", "/")
    if p.startswith("tests/") or "/tests/" in p:
        return True
    name = p.rsplit("/", 1)[-1]
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"
