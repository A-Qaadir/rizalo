"""Parse pytest JUnit XML into ``ParsedTestResult`` records.

Defensive against the two shapes pytest can emit — one <testsuite>
inside a <testsuites> wrapper, or a bare <testsuite> root — and against
missing optional attributes (time, file, line).
"""

from __future__ import annotations

from dataclasses import dataclass

# defusedxml guards against XXE and billion-laughs. The XML we parse
# comes from inside the sandbox, where test code is untrusted; defence
# in depth is cheap.
from defusedxml import (
    ElementTree as ElementTree_,  # type: ignore[import-untyped]  # noqa: N817 — kept short downstream via alias below
)

ET = ElementTree_


@dataclass(frozen=True)
class ParsedTestResult:
    classname: str
    name: str
    file: str | None
    line: int | None
    outcome: str  # passed / failed / error / skipped
    duration_seconds: float
    message: str | None
    traceback: str | None


@dataclass(frozen=True)
class ParsedTestSuite:
    total: int
    passed: int
    failed: int
    errored: int
    skipped: int
    duration_seconds: float
    results: list[ParsedTestResult]


def parse_junit_xml(xml_text: str) -> ParsedTestSuite:
    try:
        root = ET.fromstring(xml_text)
    except Exception as exc:  # defusedxml raises its own ParseError subclass
        raise ValueError(f"malformed junit xml: {exc}") from exc

    suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
    results: list[ParsedTestResult] = []
    total = passed = failed = errored = skipped = 0
    duration = 0.0

    for suite in suites:
        duration += _to_float(suite.get("time"))
        for case in suite.findall("testcase"):
            r = _parse_case(case)
            results.append(r)
            total += 1
            if r.outcome == "passed":
                passed += 1
            elif r.outcome == "failed":
                failed += 1
            elif r.outcome == "error":
                errored += 1
            elif r.outcome == "skipped":
                skipped += 1

    return ParsedTestSuite(
        total=total,
        passed=passed,
        failed=failed,
        errored=errored,
        skipped=skipped,
        duration_seconds=duration,
        results=results,
    )


def _parse_case(case) -> ParsedTestResult:  # defusedxml's Element is dynamically typed
    failure = case.find("failure")
    error = case.find("error")
    skipped = case.find("skipped")

    outcome = "passed"
    message: str | None = None
    traceback: str | None = None
    detail = failure if failure is not None else (error if error is not None else skipped)
    if failure is not None:
        outcome = "failed"
    elif error is not None:
        outcome = "error"
    elif skipped is not None:
        outcome = "skipped"

    if detail is not None:
        message = detail.get("message")
        traceback = (detail.text or "").strip() or None

    line_attr = case.get("line")
    return ParsedTestResult(
        classname=case.get("classname") or "",
        name=case.get("name") or "",
        file=case.get("file"),
        line=int(line_attr) if line_attr and line_attr.isdigit() else None,
        outcome=outcome,
        duration_seconds=_to_float(case.get("time")),
        message=message,
        traceback=traceback,
    )


def _to_float(v: str | None) -> float:
    try:
        return float(v) if v is not None else 0.0
    except ValueError:
        return 0.0
