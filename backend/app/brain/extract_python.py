"""Python AST → CodeSymbol extractor.

Walks a workspace directory; yields one dataclass per symbol. Pure
function — no IO outside reading files, no DB. The service layer
(brain/service.py) is responsible for persisting.

What we capture per symbol:
  - kind:              function | class | method | import
  - qualified_name:    dotted path as seen from the repo root
                         e.g. app.auth.login.LoginService.authenticate
  - file_path:         relative POSIX path
  - line_start/end:    1-based, inclusive
  - docstring_summary: first line of the docstring, truncated

What we do NOT capture (yet):
  - decorators, type annotations (landing with the typed-symbol ADR)
  - call graph / usage (Phase 11e)
  - nested functions as separate rows (only top-level + methods)
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class ExtractedSymbol:
    language: str            # "python"
    kind: str                # "function" | "class" | "method" | "import"
    qualified_name: str
    file_path: str           # POSIX, relative to workspace root
    line_start: int
    line_end: int
    docstring_summary: str | None


# Directories we NEVER descend into. Standard ignores + anything that
# looks like an artefact or a vendored copy.
_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn",
    ".venv", "venv", "env",
    "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".nox",
    "build", "dist", ".eggs", "site-packages",
    ".next", ".nuxt",
})


def _module_qname(rel_posix: str) -> str:
    """Convert "app/auth/login.py" → "app.auth.login"."""
    p = PurePosixPath(rel_posix)
    parts = list(p.parts)
    if parts and parts[-1] == "__init__.py":
        parts = parts[:-1]
    elif parts and parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    return ".".join(parts)


def _first_docline(node: ast.AST) -> str | None:
    if not isinstance(
        node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    ):
        return None
    doc = ast.get_docstring(node)
    if not doc:
        return None
    line = doc.strip().splitlines()[0].strip()
    return line[:300] if line else None


def _extract_file(
    rel_posix: str, src: str,
) -> Iterator[ExtractedSymbol]:
    """Yield symbols from a single .py file.

    On SyntaxError, yield nothing (the file was unparseable — we
    report that as a whole at the scan level, not per-symbol).
    """
    try:
        tree = ast.parse(src, filename=rel_posix)
    except SyntaxError:
        return

    module_qname = _module_qname(rel_posix)

    # Top-level imports — one per alias, flattened.
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield ExtractedSymbol(
                    language="python",
                    kind="import",
                    qualified_name=alias.name,
                    file_path=rel_posix,
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    docstring_summary=None,
                )
        elif isinstance(node, ast.ImportFrom):
            # `from pkg import a, b` → two rows with qualified_name
            # "pkg.a" and "pkg.b". Relative imports (`from .x`) carry
            # as "<module>.x" using the enclosing module qname.
            base = node.module or ""
            if node.level > 0:
                # Resolve the relative import against the current module
                parts = module_qname.split(".")
                base_parts = parts[: max(0, len(parts) - node.level)]
                if base:
                    base_parts.append(base)
                base = ".".join(base_parts)
            for alias in node.names:
                name = alias.name if alias.name != "*" else "*"
                qname = f"{base}.{name}" if base else name
                yield ExtractedSymbol(
                    language="python",
                    kind="import",
                    qualified_name=qname,
                    file_path=rel_posix,
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    docstring_summary=None,
                )

    # Top-level classes + functions. Methods come as nested inside
    # class bodies.
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            cls_qname = f"{module_qname}.{node.name}" if module_qname else node.name
            yield ExtractedSymbol(
                language="python",
                kind="class",
                qualified_name=cls_qname,
                file_path=rel_posix,
                line_start=node.lineno,
                line_end=node.end_lineno or node.lineno,
                docstring_summary=_first_docline(node),
            )
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield ExtractedSymbol(
                        language="python",
                        kind="method",
                        qualified_name=f"{cls_qname}.{sub.name}",
                        file_path=rel_posix,
                        line_start=sub.lineno,
                        line_end=sub.end_lineno or sub.lineno,
                        docstring_summary=_first_docline(sub),
                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield ExtractedSymbol(
                language="python",
                kind="function",
                qualified_name=f"{module_qname}.{node.name}" if module_qname else node.name,
                file_path=rel_posix,
                line_start=node.lineno,
                line_end=node.end_lineno or node.lineno,
                docstring_summary=_first_docline(node),
            )


def extract_python(workspace: Path) -> Iterator[ExtractedSymbol]:
    """Walk `workspace`, yield one ExtractedSymbol per symbol found.

    Skips _SKIP_DIRS, skips non-.py files. Safe on broken symlinks.
    """
    root = workspace.resolve()
    for p in sorted(root.rglob("*.py")):
        # Skip anything under a skip-dir.
        if any(part in _SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            continue
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = PurePosixPath(p.relative_to(root).as_posix()).as_posix()
        yield from _extract_file(rel, src)
