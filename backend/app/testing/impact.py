"""Change-impact analysis.

Given a workspace and a set of changed files, decide which test files
actually depend on those changes so the verifier can run just those
instead of the whole suite. Falls back to "run everything" whenever the
decision can't be made safely (parse error, unimportable module,
non-``.py`` change).

Algorithm, in one paragraph:

1. Walk every ``.py`` file in the workspace; parse each with ``ast`` and
   extract every ``import x`` and ``from x import y`` into a module
   name.
2. For each imported module name, resolve it to a file path within
   the workspace (``pkg/sub.py`` or ``pkg/sub/__init__.py``). Unresolved
   imports are ignored \u2014 they point to third-party packages that this
   analysis doesn't care about.
3. Store edges as ``graph[importer] = {importee, ...}`` in **unresolved
   direction**: a file maps to the files it imports. We reverse it when
   we want the transitive closure "every file that imports X".
4. Test selection: given a set of changed files, walk the reverse graph
   (BFS) and return every test file reachable from any changed file.
   A changed file that is itself a test file is included directly.

Limits deliberately applied:
- No runtime import of repo code \u2014 it is still untrusted.
- No following of dynamic imports (``importlib``, ``__import__``)
  because we cannot know their targets statically. If we see one, the
  containing file is marked "unsafe" and any patch that touches
  something it imports falls back to the full suite.
- No handling of relative imports beyond one level (``from . import x``,
  ``from .mod import x``). Deeper relative chains fall back.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

from app.testing.paths import is_test_path

# Directories that are never worth walking — they hold vendored code,
# build output, VCS state, or cached bytecode.
_SKIP_DIRS = frozenset(
    {
        ".venv",
        "venv",
        "env",
        ".env",
        "node_modules",
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        "build",
        "dist",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "site-packages",
    }
)


@dataclass
class ImportGraph:
    # Each key is a workspace-relative POSIX path of a .py file.
    # The value is the set of workspace-relative paths that file imports
    # (only ones we could resolve inside the workspace).
    imports: dict[str, set[str]] = field(default_factory=dict)
    # Files whose static analysis gave up (parse error, dynamic import).
    # A change that touches one of these forces full-suite fallback.
    unsafe: set[str] = field(default_factory=set)

    def importers_of(self, path: str) -> set[str]:
        """All files that directly import `path`."""
        return {src for src, dsts in self.imports.items() if path in dsts}


def build_import_graph(workspace: Path) -> ImportGraph:
    workspace = workspace.resolve()
    all_py: list[Path] = [
        p for p in workspace.rglob("*.py")
        if p.is_file() and not _in_skip_dir(p, workspace)
    ]

    # Map every module name we can see to its primary file so we can
    # resolve imports later. Supports `pkg.sub` -> `pkg/sub.py` and
    # `pkg/sub/__init__.py`.
    module_to_file: dict[str, str] = {}
    for p in all_py:
        rel = _relposix(p, workspace)
        mod = _path_to_module(rel)
        if mod is not None:
            module_to_file.setdefault(mod, rel)

    graph = ImportGraph()
    for p in all_py:
        rel = _relposix(p, workspace)
        try:
            source = p.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source, filename=rel)
        except (SyntaxError, OSError):
            graph.unsafe.add(rel)
            graph.imports.setdefault(rel, set())
            continue

        edges: set[str] = set()
        unsafe = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = module_to_file.get(alias.name)
                    if target:
                        edges.add(target)
            elif isinstance(node, ast.ImportFrom):
                mod_name = _resolve_from_import(node, rel)
                if mod_name is None:
                    unsafe = True
                    continue
                target = module_to_file.get(mod_name)
                if target:
                    edges.add(target)
                # Also pick up `from pkg import sub` where `sub` is itself
                # an importable module.
                for alias in node.names:
                    candidate = f"{mod_name}.{alias.name}" if mod_name else alias.name
                    sub = module_to_file.get(candidate)
                    if sub:
                        edges.add(sub)
            elif isinstance(node, ast.Call):
                # Dynamic imports we can't resolve statically.
                func = node.func
                name = _call_name(func)
                if name in ("__import__", "importlib.import_module"):
                    unsafe = True

        graph.imports[rel] = edges
        if unsafe:
            graph.unsafe.add(rel)
    return graph


def select_tests(
    graphs: ImportGraph | list[ImportGraph],
    changed_files: list[str],
    *,
    test_path_predicate=is_test_path,
) -> tuple[list[str], str | None]:
    """Return (selected_test_files, reason_for_fallback_or_None).

    A reason string means the caller MUST run the full suite:
      - a changed file isn't a .py file (config, template, binary)
      - a changed file is marked unsafe (dynamic import nearby)
      - a changed file transitively hits an unsafe file

    ``graphs`` may be a single ImportGraph or a list. Passing BOTH the
    before- and after-patch graphs catches tests whose reverse-import
    edge existed only in one of them (e.g. a removed re-export file)
    \u2014 the verifier uses this to avoid a false ``fixed`` verdict.
    """
    if isinstance(graphs, ImportGraph):
        graphs = [graphs]

    if not changed_files:
        return [], "no files changed"

    for f in changed_files:
        if not f.endswith(".py"):
            return [], f"non-python file changed: {f}"
        for g in graphs:
            if f in g.unsafe:
                return [], f"changed file has dynamic imports: {f}"

    # Reverse BFS in each graph; union the reachable sets.
    reachable: set[str] = set()
    hit_unsafe: str | None = None
    for g in graphs:
        frontier: list[str] = list(changed_files)
        seen = set(frontier)
        while frontier:
            current = frontier.pop()
            reachable.add(current)
            for importer in g.importers_of(current):
                if importer in g.unsafe:
                    hit_unsafe = importer
                if importer not in seen:
                    seen.add(importer)
                    frontier.append(importer)
    if hit_unsafe is not None:
        return [], f"reverse-import closure crosses unsafe file: {hit_unsafe}"

    selected = sorted(f for f in reachable if test_path_predicate(f))
    return selected, None


def _relposix(p: Path, root: Path) -> str:
    return p.resolve().relative_to(root).as_posix()


def _in_skip_dir(p: Path, root: Path) -> bool:
    try:
        rel = p.resolve().relative_to(root)
    except ValueError:
        return True
    return any(part in _SKIP_DIRS for part in rel.parts)


def _path_to_module(rel: str) -> str | None:
    if rel.endswith("/__init__.py"):
        rel = rel[: -len("/__init__.py")]
    elif rel.endswith(".py"):
        rel = rel[: -len(".py")]
    else:
        return None
    if not rel or ".." in rel.split("/"):
        return None
    return rel.replace("/", ".")


def _resolve_from_import(node: ast.ImportFrom, importer_rel: str) -> str | None:
    """Return the absolute module name the `from X import ...` refers to,
    or None if it's a relative import we can't resolve safely."""
    if not node.level:
        return node.module
    # Relative import. Compute the package of the importer.
    pkg_parts = importer_rel.split("/")[:-1]  # drop filename
    # Walk up `level - 1` packages (level=1 -> current package).
    if node.level - 1 > len(pkg_parts):
        return None
    base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
    if node.module:
        base += node.module.split(".")
    return ".".join(base) if base else None


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        if parent is None:
            return None
        return f"{parent}.{node.attr}"
    return None
