"""Run pytest on a cloned revision inside the sandbox and persist the
results.

The runner writes the JUnit XML to /tmp (the sandbox's tmpfs) and
`cat`s it back on stdout so we never need a writable host mount.
"""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.models.repository import RepoRevision, Repository
from app.models.testing import TestResult, TestRun
from app.sandbox import DockerSandbox, SandboxError, SandboxLimits, SandboxSpec
from app.sandbox.docker_backend import RUNNER_IMAGE
from app.testing.junit import ParsedTestSuite, parse_junit_xml

logger = structlog.get_logger(__name__)

# Marker lines emitted by the shell wrapper so we can separate the
# JUnit XML from pytest's own stdout (which pytest can't be told to
# suppress entirely without hiding errors we may need).
_XML_START = "---RIZALO-JUNIT-XML-START---"
_XML_END = "---RIZALO-JUNIT-XML-END---"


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
        test_path: str = "tests",
        walltime_seconds: int = 60,
    ) -> UUID:
        self._sandbox.ensure_runner_image()

        xml_tmp = "/tmp/junit.xml"
        shell = (
            # pip isn't available in the alpine runner and we don't want
            # network anyway; rely on whatever is already on PYTHONPATH /
            # importable from /workspace.
            f"cd /workspace && "
            f"python -m pytest --junitxml={xml_tmp} --tb=short {test_path}; "
            f"rc=$?; "
            f'echo "{_XML_START}"; cat {xml_tmp} 2>/dev/null || true; echo "{_XML_END}"; '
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
                command="pytest " + test_path,
                status="error",
                duration_seconds=duration,
                killed_by=None,
            )
            self._session.add(run)
            self._session.commit()
            logger.error("test_run_sandbox_error", error=str(exc))
            return run.id

        xml = _extract_xml(result.stdout)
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
            command="pytest " + test_path,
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


def _extract_xml(stdout: str) -> str | None:
    s = stdout.find(_XML_START)
    e = stdout.find(_XML_END)
    if s == -1 or e == -1 or e <= s:
        return None
    return stdout[s + len(_XML_START) : e].strip() or None
