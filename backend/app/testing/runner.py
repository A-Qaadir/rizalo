"""Run pytest on a cloned revision inside the sandbox and persist the
results.

The runner writes the JUnit XML to /tmp (the sandbox's tmpfs) and
`cat`s it back on stdout so we never need a writable host mount.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from uuid import UUID, uuid4

import structlog
from sqlalchemy.orm import Session

from app.models.repository import RepoRevision, Repository
from app.models.testing import TestResult, TestRun
from app.sandbox import DockerSandbox, SandboxError, SandboxLimits, SandboxSpec
from app.sandbox.docker_backend import RUNNER_IMAGE
from app.testing.junit import ParsedTestSuite, parse_junit_xml

logger = structlog.get_logger(__name__)

# test_path is interpolated into `sh -c`; keep the charset narrow so a
# caller can never smuggle shell metacharacters through. Covers paths,
# globs with a single `*`, and parent segments. Everything else is refused.
_TEST_PATH_RE = re.compile(r"^[A-Za-z0-9_./*-]+$")


class InvalidTestPath(ValueError):
    """Raised when `test_path` contains characters that would be unsafe
    to interpolate into a shell command."""


def _validate_test_path(test_path: str) -> str:
    if not test_path or not _TEST_PATH_RE.match(test_path):
        raise InvalidTestPath(
            f"test_path {test_path!r} has characters outside [A-Za-z0-9_./*-]"
        )
    if ".." in test_path.split("/"):
        raise InvalidTestPath("test_path must not contain parent-dir segments")
    return test_path


class TestRunService:
    # Tell pytest not to collect this as a test class (has __init__).
    __test__ = False

    def __init__(self, session: Session, sandbox: DockerSandbox) -> None:
        self._session = session
        self._sandbox = sandbox

    def run_pytest(
        self,
        *,
        repository: Repository,
        revision: RepoRevision,
        workspace_path: Path,
        test_path: str | list[str] = "tests",
        walltime_seconds: int = 60,
    ) -> UUID:
        # Accept either a single path or a list of them (change-impact
        # analysis selects multiple test files). Each is validated so a
        # caller can never smuggle shell metacharacters through.
        if isinstance(test_path, str):
            paths = [_validate_test_path(test_path)]
        else:
            paths = [_validate_test_path(p) for p in test_path]
            if not paths:
                raise InvalidTestPath("test_path list must not be empty")
        test_arg = " ".join(paths)
        cmd_log = "pytest " + test_arg

        self._sandbox.ensure_runner_image()

        xml_tmp = "/tmp/junit.xml"
        # Per-run markers so a payload that happens to print the literal
        # marker can't corrupt our XML extraction.
        marker_nonce = uuid4().hex
        xml_start = f"---RIZALO-JUNIT-XML-START-{marker_nonce}---"
        xml_end = f"---RIZALO-JUNIT-XML-END-{marker_nonce}---"
        shell = (
            # pip isn't available in the alpine runner and we don't want
            # network anyway; rely on whatever is already on PYTHONPATH /
            # importable from /workspace.
            f"cd /workspace && "
            f"python -m pytest --junitxml={xml_tmp} --tb=short {test_arg}; "
            f"rc=$?; "
            f'echo "{xml_start}"; cat {xml_tmp} 2>/dev/null || true; echo "{xml_end}"; '
            f"exit $rc"
        )
        spec = SandboxSpec(
            image=RUNNER_IMAGE,
            command=["sh", "-c", shell],
            workspace=workspace_path,
            cwd="/workspace",
            env={"PYTHONDONTWRITEBYTECODE": "1"},
            limits=SandboxLimits(walltime_seconds=walltime_seconds),
            kind="test_run",
        )

        started = time.monotonic()
        try:
            result = self._sandbox.run(spec)
        except SandboxError as exc:
            duration = time.monotonic() - started
            run = TestRun(
                tenant_id=repository.tenant_id,
                repository_id=repository.id,
                revision_id=revision.id,
                command=cmd_log,
                status="error",
                duration_seconds=duration,
                killed_by=None,
            )
            self._session.add(run)
            self._session.commit()
            logger.error("test_run_sandbox_error", error=str(exc))
            return run.id

        xml = _extract_xml(result.stdout, xml_start, xml_end)
        suite: ParsedTestSuite | None = None
        if xml:
            try:
                suite = parse_junit_xml(xml)
            except ValueError as exc:
                logger.warning("junit_parse_failed", error=str(exc))

        status = "ok" if (result.exit_code == 0 and suite is not None) else "failed"
        if result.killed_by is not None:
            status = "error"

        run = TestRun(
            tenant_id=repository.tenant_id,
            repository_id=repository.id,
            revision_id=revision.id,
            command=cmd_log,
            status=status,
            duration_seconds=result.duration_seconds,
            total=suite.total if suite else 0,
            passed=suite.passed if suite else 0,
            failed=suite.failed if suite else 0,
            errored=suite.errored if suite else 0,
            skipped=suite.skipped if suite else 0,
            killed_by=result.killed_by,
        )
        self._session.add(run)
        self._session.flush()  # need run.id for child rows

        if suite is not None:
            for r in suite.results:
                self._session.add(
                    TestResult(
                        tenant_id=repository.tenant_id,
                        test_run_id=run.id,
                        classname=r.classname,
                        name=r.name,
                        file=r.file,
                        line=r.line,
                        outcome=r.outcome,
                        duration_seconds=r.duration_seconds,
                        message=r.message,
                        traceback=r.traceback,
                    )
                )

        self._session.commit()
        logger.info(
            "test_run_recorded",
            run_id=str(run.id),
            total=run.total,
            failed=run.failed,
            status=status,
        )
        return run.id


def _extract_xml(stdout: str, start: str, end: str) -> str | None:
    s = stdout.find(start)
    e = stdout.find(end)
    if s == -1 or e == -1 or e <= s:
        return None
    return stdout[s + len(start) : e].strip() or None
