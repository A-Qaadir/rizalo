"""Thin wrapper around `pip-audit`.

Introduced in Phase 9c alongside the fastapi + redis bump that cleared
all 19 CVEs the initial scan found. The wrapper exists so that if we
ever need to temporarily accept a CVE, we'd do so through a reviewable
`.pip-audit-ignore.toml` with `reason` / `owner` / `expires` fields
(and this wrapper would parse them and refuse expired entries). For
now no ignore file exists — the audit runs clean by design.

Exits:
  0 — no vulnerabilities
  1 — at least one unignored vulnerability
  2 — bad ignore file (expired / malformed), if one exists
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

try:
    import tomllib
except ImportError:  # pragma: no cover
    import tomli as tomllib  # type: ignore


def _load_live_ignores(path: Path) -> tuple[list[str], list[str]]:
    """Return (live_ids, errors). An entry whose `expires` is in the
    past is an error, not a live ignore — we refuse to pass it to
    pip-audit."""
    if not path.exists():
        return [], []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    ignores = data.get("ignores", {})

    today = date.today()
    live: list[str] = []
    errs: list[str] = []
    for advisory_id, meta in ignores.items():
        if not isinstance(meta, dict):
            errs.append(f"{advisory_id}: entry must be a table with reason/owner/expires")
            continue
        for required in ("reason", "owner", "expires"):
            if required not in meta:
                errs.append(f"{advisory_id}: missing required field '{required}'")
        if "expires" in meta:
            exp = meta["expires"]
            if not isinstance(exp, date):
                errs.append(f"{advisory_id}: expires must be a TOML date (YYYY-MM-DD)")
            elif exp < today:
                errs.append(
                    f"{advisory_id}: ignore expired on {exp.isoformat()} — "
                    f"re-review or drop the entry"
                )
            else:
                live.append(advisory_id)
    return live, errs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--ignore-file",
        type=Path,
        default=Path(__file__).resolve().parents[2] / ".pip-audit-ignore.toml",
    )
    parser.add_argument(
        "requirement_root",
        nargs="?",
        default=str(Path(__file__).resolve().parents[1]),
    )
    args = parser.parse_args()

    live_ignores, errors = _load_live_ignores(args.ignore_file)
    if errors:
        print("pip-audit ignore file is invalid:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 2

    cmd = [
        sys.executable, "-m", "pip_audit",
        "--strict", "--progress-spinner=off",
    ]
    for adv in live_ignores:
        cmd.extend(["--ignore-vuln", adv])
    cmd.append(args.requirement_root)

    print(f"$ {' '.join(cmd)}")
    result = subprocess.run(cmd)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
