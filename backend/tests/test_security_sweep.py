"""Phase 8b \u2014 security sweep scanner correctness."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.security_sweep import Finding, run


# ---- unit: pattern classes ----


def test_detects_anthropic_key(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        'API_KEY = "sk-ant-ApiKey01abcdefghij1234567890"\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    rules = {f.rule for f in findings}
    # Both the anthropic pattern AND the assigned_api_key heuristic
    # should fire; either is a real finding.
    assert "anthropic_api_key" in rules


def test_detects_aws_access_key(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text('aws = "AKIAIOSFODNN7EXAMPLE"\n', encoding="utf-8")
    findings = run(tmp_path, baseline_file=None)
    assert any(f.rule == "aws_access_key" for f in findings)


def test_detects_github_token(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        'tok = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    assert any(f.rule == "github_token" for f in findings)


def test_detects_rizalo_bearer_token(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        'tok = "rzlo_0123456789abcdef0123456789abcdef"\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    assert any(f.rule == "rizalo_bearer_token" for f in findings)


def test_detects_assigned_secret_only_when_high_entropy(tmp_path: Path) -> None:
    # Low-entropy: repeating pattern, clearly not a secret.
    (tmp_path / "ok.py").write_text(
        'password = "aaaaaaaaaaaaaaaaaaaaaaaaaa"\n',
        encoding="utf-8",
    )
    # High-entropy placeholder in a non-baselined file.
    (tmp_path / "bad.py").write_text(
        'api_key = "Xh83jQ9zPq2wV7fL6kR4nM1bYc0DtE5s"\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    files = {Path(f.file).name for f in findings}
    assert "bad.py" in files
    assert "ok.py" not in files


def test_detects_raw_sql_fstring(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        'session.execute(text(f"SELECT * FROM t WHERE id = {user_input}"))\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    assert any(f.category == "raw_sql" and f.rule == "sql_fstring" for f in findings)


def test_detects_raw_sql_percent_and_format(tmp_path: Path) -> None:
    (tmp_path / "pct.py").write_text(
        'session.execute(text("SELECT %s" % user))\n', encoding="utf-8",
    )
    (tmp_path / "fmt.py").write_text(
        'session.execute(text("SELECT {}".format(user)))\n', encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    rules = {f.rule for f in findings}
    assert "sql_percent" in rules
    assert "sql_format" in rules


def test_bound_text_sql_is_ok(tmp_path: Path) -> None:
    """text("SELECT :name") with bind params is the SAFE pattern."""
    (tmp_path / "ok.py").write_text(
        'session.execute(text("SELECT * FROM t WHERE id = :id"), {"id": uid})\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    assert all(f.category != "raw_sql" for f in findings)


def test_detects_log_leak(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        'logger.info("auth", token=raw_token, user=user.id)\n',
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=None)
    assert any(f.category == "log_leak" for f in findings)


# ---- baseline + CLI behaviour ----


def test_baseline_suppresses_secret_findings_only(tmp_path: Path) -> None:
    (tmp_path / "env.example").write_text(
        'api_key = "Xh83jQ9zPq2wV7fL6kR4nM1bYc0DtE5s"\n',
        encoding="utf-8",
    )
    # Raw SQL in the same file must STILL fire.
    (tmp_path / "env.example").write_text(
        'api_key = "Xh83jQ9zPq2wV7fL6kR4nM1bYc0DtE5s"\n'
        'session.execute(text(f"SELECT {x}"))\n',
        encoding="utf-8",
    )
    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps({"allowed_placeholder_files": ["env.example"]}),
        encoding="utf-8",
    )
    findings = run(tmp_path, baseline_file=baseline)
    cats = {f.category for f in findings}
    assert "secret" not in cats, "baselined file should not emit secret findings"
    assert "raw_sql" in cats, "raw_sql is never baselined"


def test_cli_exits_nonzero_on_findings(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text('aws = "AKIAIOSFODNN7EXAMPLE"\n', encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts" / "security_sweep.py"
    proc = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        capture_output=True, text=True, timeout=20,
    )
    assert proc.returncode == 1
    assert "aws_access_key" in proc.stdout


def test_cli_exits_zero_on_clean(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        "def hello():\n    return 'world'\n", encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[1] / "scripts" / "security_sweep.py"
    proc = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        capture_output=True, text=True, timeout=20,
    )
    assert proc.returncode == 0
    assert "0 findings" in proc.stdout


# ---- integration: sweep the actual repo ----


def test_real_repo_is_clean() -> None:
    """The living contract: the repo passes its own sweep.

    If a real finding lands here, the scanner caught something that
    needs fixing in the code, NOT suppressing in the baseline.
    """
    repo_root = Path(__file__).resolve().parents[2]
    baseline = repo_root / ".security-sweep-baseline.json"
    findings = run(repo_root, baseline_file=baseline if baseline.exists() else None)
    if findings:
        msg = "\n".join(f"  [{f.category}:{f.rule}] {f.file}:{f.line}" for f in findings)
        pytest.fail(f"security sweep is NOT clean:\n{msg}")
