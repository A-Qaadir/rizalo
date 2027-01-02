"""TypeScript + TSX symbol extractor (Phase 11d).

Walks a workspace directory, yields one ExtractedSymbol per symbol
found. Same `ExtractedSymbol` dataclass as the Python extractor — the
service layer is indifferent to the source language.

Uses `tree-sitter-typescript`, which ships both a TypeScript grammar
(.ts) and a TSX grammar (.tsx). JavaScript (.js/.jsx) is ALSO handled
by the TypeScript grammar — it's a strict superset at the parser
level, so parsing a .js file with the TS grammar works and yields
the same symbol shapes.

What we capture:
  - function            top-level `function foo() {}` / `export function`
  - class               `class Foo {}` / `export class`
  - method              methods inside a class body
  - interface           `interface Foo {}`
  - type                `type Foo = …`
  - import              each named import, default import, namespace import
                          flattened so `import {a, b} from "./x"` → 2 rows

What we do NOT capture yet:
  - const-arrow-fns at module scope (next iteration; ambiguous kind:
    sometimes they're types, sometimes callbacks, sometimes real
    factories. Python doesn't have this ambiguity.)
  - JSX element types / React components as a distinct kind
  - Decorators, generics

Graceful on parse errors: tree-sitter ALWAYS returns a tree, even
for totally invalid input; nodes we can't name just yield nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser

from app.brain.extract_python import ExtractedSymbol

logger = logging.getLogger(__name__)


# Build the parsers once — tree-sitter language objects are safe to
# share across threads/requests, parsers less so (one per extract call).
_TS_LANG = Language(tsts.language_typescript())
_TSX_LANG = Language(tsts.language_tsx())

# Same ignore list as the Python extractor, plus TS build artefacts.
_SKIP_DIRS = frozenset({
    ".git", ".hg", ".svn",
    ".venv", "venv", "env",
    "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".nox",
    "build", "dist", ".eggs", "site-packages",
    ".next", ".nuxt", ".turbo", ".svelte-kit", ".astro",
    "coverage", ".nyc_output",
})

_TS_EXTENSIONS = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"})


def _module_qname(rel_posix: str) -> str:
    """Convert "src/auth/login.ts" → "src.auth.login"."""
    p = PurePosixPath(rel_posix)
    parts = list(p.parts)
    # Strip extension.
    if parts:
        last = parts[-1]
        for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
            if last.endswith(ext):
                parts[-1] = last[: -len(ext)]
                break
        # index.ts is the "directory" module by convention.
        if parts[-1] in {"index", "mod"}:
            parts = parts[:-1]
    return ".".join(parts)


def _get_text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _named_child(node: Node, name: str) -> Node | None:
    """Return the first child matching a field name (tree-sitter field accessor)."""
    return node.child_by_field_name(name)


def _leading_jsdoc_line(prev_sibling: Node | None, src: bytes) -> str | None:
    """Best-effort JSDoc first-line extraction.

    If the previous sibling is a `comment` that looks like `/** … */`,
    take the first non-empty line after stripping the leading `*`.
    Tree-sitter exposes comments as `comment` nodes at the same
    siblings level as the declaration.
    """
    if prev_sibling is None or prev_sibling.type != "comment":
        return None
    text = _get_text(prev_sibling, src).strip()
    if not text.startswith("/**"):
        return None
    # Strip /** … */ and per-line * prefixes.
    inner = text[3:-2] if text.endswith("*/") else text[3:]
    for line in inner.splitlines():
        stripped = line.strip().lstrip("*").strip()
        if stripped:
            return stripped[:300]
    return None


def _emit_import(
    node: Node, src: bytes, rel: str,
) -> Iterator[ExtractedSymbol]:
    """`import x from "y"`, `import { a, b } from "y"`, `import * as n from "y"`.

    Flatten to one symbol per imported name.
    """
    line_start = node.start_point[0] + 1
    line_end = node.end_point[0] + 1

    # Find the source string — always the last string-literal child.
    source = ""
    for child in node.children:
        if child.type == "string":
            # Strip quotes.
            source = _get_text(child, src)
            if len(source) >= 2 and source[0] in {'"', "'"}:
                source = source[1:-1]

    # The import_clause holds default + named + namespace imports.
    clause = _named_child(node, "source")  # fallback if no import clause
    # Walk named children to find each imported identifier.
    for child in node.children:
        if child.type == "import_clause":
            for sub in child.children:
                if sub.type == "identifier":
                    # default import: `import Foo from "..."`
                    name = _get_text(sub, src)
                    yield ExtractedSymbol(
                        language="typescript",
                        kind="import",
                        qualified_name=f"{source}.{name}" if source else name,
                        file_path=rel,
                        line_start=line_start,
                        line_end=line_end,
                        docstring_summary=None,
                    )
                elif sub.type == "named_imports":
                    for ni in sub.children:
                        if ni.type == "import_specifier":
                            # Each import_specifier has an identifier
                            # (the imported name). Alias is ignored
                            # for qname purposes.
                            name_node = _named_child(ni, "name")
                            if name_node is None:
                                # Fallback: first identifier child
                                for c in ni.children:
                                    if c.type == "identifier":
                                        name_node = c
                                        break
                            if name_node is not None:
                                name = _get_text(name_node, src)
                                yield ExtractedSymbol(
                                    language="typescript",
                                    kind="import",
                                    qualified_name=f"{source}.{name}" if source else name,
                                    file_path=rel,
                                    line_start=line_start,
                                    line_end=line_end,
                                    docstring_summary=None,
                                )
                elif sub.type == "namespace_import":
                    # `import * as n from "y"` — the qname is the source.
                    for c in sub.children:
                        if c.type == "identifier":
                            alias = _get_text(c, src)
                            yield ExtractedSymbol(
                                language="typescript",
                                kind="import",
                                qualified_name=f"{source}.*" if source else alias,
                                file_path=rel,
                                line_start=line_start,
                                line_end=line_end,
                                docstring_summary=None,
                            )


def _emit_class(
    node: Node, src: bytes, rel: str, module_qname: str,
    prev: Node | None,
) -> Iterator[ExtractedSymbol]:
    name_node = _named_child(node, "name")
    if name_node is None:
        return
    name = _get_text(name_node, src)
    cls_qname = f"{module_qname}.{name}" if module_qname else name
    yield ExtractedSymbol(
        language="typescript",
        kind="class",
        qualified_name=cls_qname,
        file_path=rel,
        line_start=node.start_point[0] + 1,
        line_end=node.end_point[0] + 1,
        docstring_summary=_leading_jsdoc_line(prev, src),
    )
    body = _named_child(node, "body")
    if body is not None:
        prev_method: Node | None = None
        for child in body.children:
            if child.type in {"method_definition", "method_signature"}:
                name_sub = _named_child(child, "name")
                if name_sub is not None:
                    yield ExtractedSymbol(
                        language="typescript",
                        kind="method",
                        qualified_name=f"{cls_qname}.{_get_text(name_sub, src)}",
                        file_path=rel,
                        line_start=child.start_point[0] + 1,
                        line_end=child.end_point[0] + 1,
                        docstring_summary=_leading_jsdoc_line(prev_method, src),
                    )
            prev_method = child


def _emit_function(
    node: Node, src: bytes, rel: str, module_qname: str,
    prev: Node | None,
) -> Iterator[ExtractedSymbol]:
    name_node = _named_child(node, "name")
    if name_node is None:
        return
    name = _get_text(name_node, src)
    yield ExtractedSymbol(
        language="typescript",
        kind="function",
        qualified_name=f"{module_qname}.{name}" if module_qname else name,
        file_path=rel,
        line_start=node.start_point[0] + 1,
        line_end=node.end_point[0] + 1,
        docstring_summary=_leading_jsdoc_line(prev, src),
    )


def _emit_interface_or_type(
    kind: str, node: Node, src: bytes, rel: str, module_qname: str,
    prev: Node | None,
) -> Iterator[ExtractedSymbol]:
    name_node = _named_child(node, "name")
    if name_node is None:
        return
    name = _get_text(name_node, src)
    yield ExtractedSymbol(
        language="typescript",
        kind=kind,
        qualified_name=f"{module_qname}.{name}" if module_qname else name,
        file_path=rel,
        line_start=node.start_point[0] + 1,
        line_end=node.end_point[0] + 1,
        docstring_summary=_leading_jsdoc_line(prev, src),
    )


def _extract_file(rel_posix: str, src: bytes) -> Iterator[ExtractedSymbol]:
    """Parse a single TS/TSX/JS file with the TypeScript grammar
    (TypeScript is a strict superset of JavaScript at the parser
    level, so a .js file parses fine with it)."""
    lang = _TSX_LANG if rel_posix.endswith((".tsx", ".jsx")) else _TS_LANG
    parser = Parser(lang)
    tree = parser.parse(src)

    module_qname = _module_qname(rel_posix)

    # Top-level declarations live in `program` (or inside
    # `export_statement` wrappers, which have the actual declaration
    # as their `declaration` field).
    prev: Node | None = None
    for node in tree.root_node.children:
        target = node
        target_prev = prev
        if node.type == "export_statement":
            decl = _named_child(node, "declaration")
            if decl is not None:
                target = decl
            else:
                # `export { a, b }` re-exports — skip, no new symbol.
                prev = node
                continue

        if target.type == "import_statement":
            yield from _emit_import(target, src, rel_posix)
        elif target.type == "class_declaration":
            yield from _emit_class(target, src, rel_posix, module_qname, target_prev)
        elif target.type == "function_declaration":
            yield from _emit_function(target, src, rel_posix, module_qname, target_prev)
        elif target.type == "interface_declaration":
            yield from _emit_interface_or_type(
                "interface", target, src, rel_posix, module_qname, target_prev,
            )
        elif target.type == "type_alias_declaration":
            yield from _emit_interface_or_type(
                "type", target, src, rel_posix, module_qname, target_prev,
            )
        prev = node


def extract_typescript(workspace: Path) -> Iterator[ExtractedSymbol]:
    """Walk `workspace`; yield one ExtractedSymbol per symbol found in
    any .ts/.tsx/.js/.jsx/.mjs/.cjs file."""
    root = workspace.resolve()
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in _TS_EXTENSIONS:
            continue
        if any(part in _SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            continue
        try:
            src = p.read_bytes()
        except OSError:
            continue
        rel = PurePosixPath(p.relative_to(root).as_posix()).as_posix()
        try:
            yield from _extract_file(rel, src)
        except Exception as exc:  # noqa: BLE001 — never let one file kill the scan
            logger.warning(
                "ts_extract_file_failed",
                extra={"path": rel, "error": type(exc).__name__},
            )
            continue
