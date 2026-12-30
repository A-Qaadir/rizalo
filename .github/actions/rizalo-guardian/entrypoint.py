"""Entrypoint for the rizalo-guardian GitHub Action.

Reads config from env vars (the action.yml composite step wires them
up), POSTs to the backend's Release Guardian endpoint, writes a job
summary in Markdown, sets action outputs, and exits non-zero based
on the `fail-on` policy.

No external dependencies — stdlib only, so the composite step runs
on any runner image that has Python 3.11+.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from typing import Any

# Exit code conventions:
#   0 = decision allowed to proceed (per fail-on policy)
#   1 = decision blocked merge per fail-on policy
#   2 = client/config error (bad URL, missing env, non-JSON response)
#   3 = backend returned non-success HTTP status
_EXIT_OK = 0
_EXIT_GATE = 1
_EXIT_CONFIG = 2
_EXIT_BACKEND = 3


# Minimal token/secret scrubber for anything echoed to CI logs. Matches
# the runtime redactor's spirit (app/runtime/redaction.py): a conservative
# denylist of well-known credential prefixes, plus Authorization/Bearer
# forms. Overmatching is fine here — the alternative is leaking a real
# token into a public log.
_SECRET_PATTERNS = [
    re.compile(r"(?i)\bbearer\s+[a-z0-9._\-]{8,}"),
    re.compile(r"(?i)\bauthorization\s*[:=]\s*\S+"),
    re.compile(r"\bsk-[a-z0-9]{16,}", re.IGNORECASE),
    re.compile(r"\bghp_[a-z0-9]{20,}", re.IGNORECASE),
    re.compile(r"\bghs_[a-z0-9]{20,}", re.IGNORECASE),
    re.compile(r"(?i)\baws_[a-z0-9_]*key[a-z0-9_]*\s*=\s*\S+"),
    re.compile(r"(?i)x-dev-tenant\s*:\s*\S+"),
    re.compile(r"(?i)x-rizalo-\S+\s*:\s*\S+"),
]


def _scrub(text: str) -> str:
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[REDACTED]", text)
    return text


_BAND_EMOJI = {
    "severe": "\U0001F6A8",   # 🚨
    "high":   "\U000026A0\uFE0F",  # ⚠️
    "moderate": "\U0001F7E1",  # 🟡
    "low":    "\U0001F7E2",   # 🟢
}

_DECISION_EMOJI = {
    "block": "\U0001F6A8",  # 🚨
    "warn":  "\U000026A0\uFE0F",  # ⚠️
    "pass":  "\U00002705",  # ✅
}


def _env(name: str, *, required: bool = True, default: str | None = None) -> str:
    v = os.environ.get(name, default)
    if required and not v:
        print(f"::error::missing env {name}", file=sys.stderr)
        sys.exit(_EXIT_CONFIG)
    return v or ""


def _post_decision(
    *,
    url: str,
    tenant: str,
    repository_id: str,
    arena_run_id: str,
    release_ref: str,
    commit_sha: str,
) -> dict[str, Any]:
    endpoint = f"{url.rstrip('/')}/repositories/{repository_id}/release-decisions"
    payload = {
        "release_ref": release_ref,
        "commit_sha": commit_sha,
        "arena_run_id": arena_run_id,
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Dev-Tenant": tenant,
        },
    )
    # One retry on transient 5xx or network blips. The decision endpoint
    # is deterministic per (arena_run_id, commit_sha) so idempotency is
    # safe. Three attempts total, 2s + 4s backoff, bounded.
    last_err: str = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            last_err = f"HTTP {exc.code}: {_scrub(detail).splitlines()[0] if detail else ''}"
            if exc.code < 500 or attempt == 2:
                print(f"::error::backend {last_err}", file=sys.stderr)
                sys.exit(_EXIT_BACKEND)
        except urllib.error.URLError as exc:
            last_err = _scrub(str(exc))[:200]
            if attempt == 2:
                print(f"::error::backend unreachable: {last_err}", file=sys.stderr)
                sys.exit(_EXIT_BACKEND)
        time.sleep(2 * (attempt + 1))
    else:  # pragma: no cover — loop always breaks or exits
        sys.exit(_EXIT_BACKEND)

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        print(f"::error::backend returned non-JSON: {exc}", file=sys.stderr)
        sys.exit(_EXIT_BACKEND)


def _write_output(name: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    # Use the GitHub Actions multiline-safe delimiter form so values
    # containing newlines survive intact.
    delim = f"rizalo_{os.urandom(8).hex()}"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"{name}<<{delim}\n{value}\n{delim}\n")


def _write_summary(markdown: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(markdown + "\n")


def _render_summary(decision: dict[str, Any], commit_sha: str) -> str:
    emoji = _DECISION_EMOJI.get(decision["decision"], "")
    risk_line = ""
    if decision.get("risk_score") is not None:
        band = decision.get("risk_band") or ""
        band_emoji = _BAND_EMOJI.get(band, "")
        risk_line = (
            f"\n- **Risk:** {band_emoji} {band} "
            f"(score {float(decision['risk_score']):.1f})"
        )
    evidence = decision.get("evidence") or {}
    arena_id = evidence.get("arena_id", "")
    verdict = evidence.get("winner_verdict") or "n/a"
    return (
        f"## {emoji} RIZALO Release Guardian — `{decision['decision'].upper()}`\n\n"
        f"- **Commit:** `{commit_sha[:12]}`\n"
        f"- **Winner verdict:** {verdict}"
        f"{risk_line}\n"
        f"- **Arena run:** `{arena_id}`\n\n"
        f"> {decision.get('rationale', '')}\n"
    )


def _gate(decision_name: str, fail_on: str) -> int:
    fail_on = fail_on.strip().lower() or "block"
    if fail_on == "never":
        return _EXIT_OK
    if fail_on == "warn":
        if decision_name in ("block", "warn"):
            return _EXIT_GATE
        return _EXIT_OK
    # default: block
    if decision_name == "block":
        return _EXIT_GATE
    return _EXIT_OK


def _mask(value: str) -> None:
    """Register a value with the Actions runner so any future echo of
    it is replaced by ***. Belt-and-suspenders: GitHub auto-masks
    values registered as ${{ secrets.X }}, but values passed through
    `with:` inputs from a calling workflow are NOT auto-masked even
    when sourced from a secret. Register them here."""
    if value:
        print(f"::add-mask::{value}")


def main() -> int:
    url = _env("RIZALO_URL")
    tenant = _env("RIZALO_TENANT")
    _mask(tenant)  # may be a bearer token in Phase 7d; mask preventively
    repository_id = _env("RIZALO_REPOSITORY_ID")
    arena_run_id = _env("RIZALO_ARENA_RUN_ID")
    release_ref = _env("RIZALO_RELEASE_REF")
    commit_sha = _env("RIZALO_COMMIT_SHA")
    fail_on = _env("RIZALO_FAIL_ON", required=False, default="block")

    decision = _post_decision(
        url=url,
        tenant=tenant,
        repository_id=repository_id,
        arena_run_id=arena_run_id,
        release_ref=release_ref,
        commit_sha=commit_sha,
    )

    _write_output("decision", decision.get("decision", ""))
    _write_output(
        "risk-score",
        "" if decision.get("risk_score") is None else f"{float(decision['risk_score']):.2f}",
    )
    _write_output("rationale", decision.get("rationale", ""))
    _write_summary(_render_summary(decision, commit_sha))

    gate_exit = _gate(decision.get("decision", "block"), fail_on)
    if gate_exit != _EXIT_OK:
        print(
            f"::error::guardian decision is '{decision.get('decision')}' "
            f"and fail-on is '{fail_on}'",
            file=sys.stderr,
        )
    return gate_exit


if __name__ == "__main__":
    raise SystemExit(main())
