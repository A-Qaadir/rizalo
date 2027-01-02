"""Phase 11d — TypeScript + TSX extractor unit tests.

Same shape as the Python extractor tests. The grammar is larger and
more permissive so we exercise each symbol kind explicitly rather
than trusting tree-sitter to 'do the right thing'.
"""

from __future__ import annotations

from pathlib import Path

from app.brain.extract_typescript import _module_qname, extract_typescript


# ---- module qname ---------------------------------------------------


def test_module_qname_strips_ts_extension() -> None:
    assert _module_qname("src/auth/login.ts") == "src.auth.login"


def test_module_qname_strips_tsx_extension() -> None:
    assert _module_qname("app/Card.tsx") == "app.Card"


def test_module_qname_handles_js() -> None:
    assert _module_qname("lib/util.js") == "lib.util"
    assert _module_qname("script.mjs") == "script"


def test_module_qname_index_is_package_root() -> None:
    assert _module_qname("src/auth/index.ts") == "src.auth"
    assert _module_qname("src/index.tsx") == "src"


# ---- symbol extraction ----------------------------------------------


def test_extracts_top_level_function(tmp_path: Path) -> None:
    (tmp_path / "util.ts").write_text(
        "/** Return greeting. */\n"
        "export function greet(name: string): string {\n"
        "  return `hello ${name}`;\n"
        "}\n",
        encoding="utf-8",
    )
    syms = list(extract_typescript(tmp_path))
    funcs = [s for s in syms if s.kind == "function"]
    assert len(funcs) == 1
    f = funcs[0]
    assert f.language == "typescript"
    assert f.qualified_name == "util.greet"
    assert f.file_path == "util.ts"
    assert f.line_start == 2
    # JSDoc leading line captured.
    assert f.docstring_summary == "Return greeting."


def test_extracts_class_with_methods(tmp_path: Path) -> None:
    (tmp_path / "svc.ts").write_text(
        "/** Handles login. */\n"
        "export class LoginService {\n"
        "  /** Check creds. */\n"
        "  authenticate(user: string, pw: string): boolean {\n"
        "    return false;\n"
        "  }\n"
        "\n"
        "  async logout(): Promise<void> {}\n"
        "}\n",
        encoding="utf-8",
    )
    syms = list(extract_typescript(tmp_path))
    by = {(s.kind, s.qualified_name) for s in syms}
    assert ("class", "svc.LoginService") in by
    assert ("method", "svc.LoginService.authenticate") in by
    assert ("method", "svc.LoginService.logout") in by
    # The class's JSDoc was attached.
    cls = next(s for s in syms if s.kind == "class")
    assert cls.docstring_summary == "Handles login."


def test_extracts_interface_and_type(tmp_path: Path) -> None:
    (tmp_path / "types.ts").write_text(
        "export interface User {\n"
        "  id: string;\n"
        "  name: string;\n"
        "}\n"
        "\n"
        "export type UserId = string;\n",
        encoding="utf-8",
    )
    kinds_by_name = {s.qualified_name: s.kind for s in extract_typescript(tmp_path)}
    assert kinds_by_name["types.User"] == "interface"
    assert kinds_by_name["types.UserId"] == "type"


def test_extracts_imports_flattened(tmp_path: Path) -> None:
    (tmp_path / "mod.ts").write_text(
        'import React from "react";\n'
        'import { useState, useEffect } from "react";\n'
        'import * as path from "node:path";\n'
        'import { Login as L } from "./auth";\n',
        encoding="utf-8",
    )
    imports = {s.qualified_name for s in extract_typescript(tmp_path) if s.kind == "import"}
    # default
    assert "react.React" in imports
    # named
    assert "react.useState" in imports
    assert "react.useEffect" in imports
    # namespace
    assert "node:path.*" in imports
    # aliased named keeps the original name in the qname
    assert "./auth.Login" in imports


def test_extracts_tsx_component(tmp_path: Path) -> None:
    (tmp_path / "Card.tsx").write_text(
        "export function Card({ title }: { title: string }) {\n"
        "  return <div>{title}</div>;\n"
        "}\n",
        encoding="utf-8",
    )
    syms = list(extract_typescript(tmp_path))
    names = {s.qualified_name for s in syms if s.kind == "function"}
    assert "Card.Card" in names


def test_skips_node_modules_and_build(tmp_path: Path) -> None:
    (tmp_path / "src.ts").write_text("export function a() {}\n", encoding="utf-8")
    for skip in ("node_modules", ".next", "dist", "build", "coverage"):
        d = tmp_path / skip
        d.mkdir()
        (d / "ignored.ts").write_text("export function shouldNotAppear() {}\n", encoding="utf-8")
    names = {s.qualified_name for s in extract_typescript(tmp_path) if s.kind == "function"}
    assert "src.a" in names
    assert not any("shouldNotAppear" in n for n in names)


def test_syntax_error_file_is_not_fatal(tmp_path: Path) -> None:
    """tree-sitter error-tolerance: a totally broken file yields what
    it can (possibly nothing), but never kills the rest of the walk."""
    (tmp_path / "ok.ts").write_text("export function a() {}\n", encoding="utf-8")
    (tmp_path / "broken.ts").write_text("function (((\n\nincomplete", encoding="utf-8")
    names = {s.qualified_name for s in extract_typescript(tmp_path) if s.kind == "function"}
    assert "ok.a" in names
    # Whatever happens with `broken.ts`, it does not crash the test.
