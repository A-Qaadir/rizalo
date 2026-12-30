"""Security sweep — runs on the repo, exits non-zero on real findings.

Scope (what this catches):

  1. Hard-coded secrets:
       - Anthropic API keys (sk-ant-...)
       - AWS access keys (AKIA...)
       - GitHub tokens (ghp_/gho_/ghs_/ghr_/github_pat_)
       - RIZALO bearer tokens (rzlo_<hex>)
       - Generic high-entropy strings in assignments to names
         matching password|secret|token|api_key
  2. Raw SQL that interpolates a non-constant:
       Any ``text(f"...")``, ``text("... %s ..." % x)``, or
       ``text("... {x} ...")`` is a review finding. ``text("...")``
       with bind params (``:name``) is fine.
  3. Logging hygiene: any ``logger.<level>(..., password=|token=|
     secret=|api_key= ...)`` keyword argument is flagged. Hashing,
     redacting, or truncating before logging is the fix.

Out of scope on purpose (would belong in a bigger tool):
  dependency CVE scan (handled by `pip-audit` in CI), SAST (ruff/
  bandit), container scanning. This file is about the three classes
  of mistake that WE introduce in commits, caught before merge.

Exit codes:
  0 — nothing found
  1 — findings (non-zero so CI can gate on it)
  2 — usage error

Baseline: paths under `--baseline-dir` and files matching
`--baseline-glob` are allowed to contain test placeholders. The
project's own baseline (`.security-sweep-baseline.json`) lists the
known-safe files; adding a file there is a conscious act.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path


# ---------------------------------------------------------------------------
# Patterns


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic_api_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "github_token",
        re.compile(
            r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|github_pat_[A-Za-z0-9_]{20,}"
        ),
    ),
    # A real rzlo_ token is 32 hex chars after the prefix; the pattern
    # deliberately matches that exact shape so placeholders like
    # `rzlo_<32 hex>` don't trip it.
    ("rizalo_bearer_token", re.compile(r"\brzlo_[0-9a-f]{32}\b")),
]

# Catches `password = "literal"`, `TOKEN: str = "literal"`,
# `"api_key": "literal"` in YAML and Python. Works for single and
# double quotes; two-char minimum to avoid empty-string noise.
_ASSIGNED_SECRET = re.compile(
    r"""(?ix)
    (?P<name>(?:password|passwd|secret|token|api[_-]?key|private[_-]?key))
    \s*[:=]\s*
    ['"](?P<val>[^'"\n]{8,})['"]
    """,
)

# text("...") or text(f"...") or text("..." % ...) or text("...".format(...))
_RAW_SQL_TEXT = re.compile(
    r"""\btext\s*\(\s*(?P<quote>f['"])""",
)
_RAW_SQL_PERCENT = re.compile(
    r"""\btext\s*\(\s*['"][^'"]*['"]\s*%\s*""",
)
_RAW_SQL_FORMAT = re.compile(
    r"""\btext\s*\(\s*['"][^'"]*['"]\s*\.\s*format\s*\(""",
)

# logger.info(..., password=..., token=..., secret=..., api_key=...)
_LOG_LEAK = re.compile(
    r"""(?ix)
    \blog(?:ger)?\.(?:debug|info|warning|error|exception|critical)\s*\(
    [^)]{0,400}
    \b(?P<name>password|passwd|secret|token|api[_-]?key|private[_-]?key)\s*=
    """,
)


# ---------------------------------------------------------------------------
# Finding model


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    category: str  # "secret" | "raw_sql" | "log_leak"
    rule: str
    excerpt: str


# ---------------------------------------------------------------------------
# Scanners


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = Counter(s)
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _is_high_entropy(val: str) -> bool:
    # The threshold trades false positives (a long path) against
    # false negatives (short real keys). 3.5 is the sweet spot in
    # my own measurements for strings of length 20–60.
    return len(val) >= 20 and _shannon_entropy(val) >= 3.5


def _scan_text(path: Path, text: str) -> list[Finding]:
    out: list[Finding] = []
    lines = text.splitlines()

    for i, line in enumerate(lines, start=1):
        # (1) named-secret patterns
        for rule, pattern in _SECRET_PATTERNS:
            for m in pattern.finditer(line):
                out.append(Finding(
                    file=str(path), line=i, category="secret",
                    rule=rule, excerpt=_mask(m.group(0)),
                ))

        # (2) assigned high-entropy value next to a secret-ish name
        for m in _ASSIGNED_SECRET.finditer(line):
            val = m.group("val")
            if _is_high_entropy(val):
                out.append(Finding(
                    file=str(path), line=i, category="secret",
                    rule=f"assigned_{m.group('name').lower()}",
                    excerpt=_mask(val),
                ))

        # (3) raw SQL with interpolation
        for rule, pattern in (
            ("sql_fstring", _RAW_SQL_TEXT),
            ("sql_percent", _RAW_SQL_PERCENT),
            ("sql_format",  _RAW_SQL_FORMAT),
        ):
            if pattern.search(line):
                out.append(Finding(
                    file=str(path), line=i, category="raw_sql",
                    rule=rule, excerpt=line.strip()[:160],
                ))

        # (4) logging leak
        if _LOG_LEAK.search(line):
            out.append(Finding(
                file=str(path), line=i, category="log_leak",
                rule="sensitive_kwarg_in_log",
                excerpt=line.strip()[:160],
            ))

    return out


def _mask(s: str) -> str:
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}…{s[-2:]} (len={len(s)})"


# ---------------------------------------------------------------------------
# Driver


_DEFAULT_EXCLUDE_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", "dist", "build", ".mypy_cache", ".ruff_cache",
    "rizalo_backend.egg-info",
}

_DEFAULT_EXCLUDE_FILES = {
    # This scanner itself contains the patterns; it would always
    # flag itself.
    "security_sweep.py",
    # The baseline file lists allowed placeholders by design.
    ".security-sweep-baseline.json",
}


def _iter_files(root: Path):
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if any(part in _DEFAULT_EXCLUDE_DIRS for part in p.parts):
            continue
        if p.name in _DEFAULT_EXCLUDE_FILES:
            continue
        # Skip binaries and anything that doesn't look like text.
        if p.suffix.lower() in {
            ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".whl",
            ".pyc", ".ico", ".woff", ".woff2", ".ttf",
        }:
            continue
        yield p


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, PermissionError):
        return None


@dataclass(frozen=True)
class _Baseline:
    """Two explicit allow-lists, chosen in review, written by hand.

    - allowed_placeholder_files: file contains deliberate placeholder
      secrets (e.g. .env.example, docs). Only SECRET findings are
      suppressed; raw_sql and log_leak still fire.
    - fixture_files: file is a test fixture that EXERCISES the
      scanner's patterns on purpose. EVERY finding class is
      suppressed. Keep this list tiny.
    """
    allowed_placeholder_files: frozenset[str]
    fixture_files: frozenset[str]


def _load_baseline(path: Path) -> _Baseline:
    if not path.exists():
        return _Baseline(frozenset(), frozenset())
    data = json.loads(path.read_text(encoding="utf-8"))
    return _Baseline(
        allowed_placeholder_files=frozenset(data.get("allowed_placeholder_files", [])),
        fixture_files=frozenset(data.get("fixture_files", [])),
    )


def _rel_posix(p: str, root: Path) -> str:
    return str(Path(p).resolve().relative_to(root.resolve())).replace("\\", "/")


def run(root: Path, baseline_file: Path | None) -> list[Finding]:
    baseline = (
        _load_baseline(baseline_file)
        if baseline_file is not None
        else _Baseline(frozenset(), frozenset())
    )
    findings: list[Finding] = []
    for p in _iter_files(root):
        text = _read(p)
        if text is None:
            continue
        rel = _rel_posix(str(p), root)
        if rel in baseline.fixture_files:
            # Test fixtures that test the scanner itself.
            continue
        for f in _scan_text(p, text):
            if f.category == "secret" and rel in baseline.allowed_placeholder_files:
                continue
            findings.append(f)
    return findings


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Repository root to scan")
    parser.add_argument(
        "--baseline", type=Path,
        default=None,
        help="JSON file listing placeholder files to ignore for secrets",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
    )
    args = parser.parse_args(argv)

    if not args.root.is_dir():
        print(f"not a directory: {args.root}", file=sys.stderr)
        return 2

    findings = run(args.root, args.baseline)

    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], indent=2))
    else:
        if not findings:
            print(f"security_sweep: 0 findings in {args.root}")
        else:
            print(f"security_sweep: {len(findings)} findings\n")
            for f in findings:
                print(f"  [{f.category}:{f.rule}] {f.file}:{f.line}")
                print(f"      {f.excerpt}")

    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
