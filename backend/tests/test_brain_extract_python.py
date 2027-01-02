"""Phase 11b — Python AST extractor unit tests."""

from __future__ import annotations

from pathlib import Path

from app.brain.extract_python import extract_python


def test_extracts_top_level_function(tmp_path: Path) -> None:
    (tmp_path / "mod.py").write_text(
        '"""Module doc."""\n'
        "\n"
        "def greet(name: str) -> str:\n"
        '    """Return a greeting."""\n'
        '    return f"hello {name}"\n',
        encoding="utf-8",
    )
    syms = list(extract_python(tmp_path))
    funcs = [s for s in syms if s.kind == "function"]
    assert len(funcs) == 1
    f = funcs[0]
    assert f.qualified_name == "mod.greet"
    assert f.language == "python"
    assert f.file_path == "mod.py"
    assert f.line_start == 3
    assert f.docstring_summary == "Return a greeting."


def test_extracts_class_with_methods(tmp_path: Path) -> None:
    (tmp_path / "svc.py").write_text(
        "class LoginService:\n"
        '    """Handles login."""\n'
        "\n"
        "    def authenticate(self, user: str, pw: str) -> bool:\n"
        "        return False\n"
        "\n"
        "    async def logout(self) -> None:\n"
        "        pass\n",
        encoding="utf-8",
    )
    syms = list(extract_python(tmp_path))
    kinds = {(s.kind, s.qualified_name) for s in syms}
    assert ("class", "svc.LoginService") in kinds
    assert ("method", "svc.LoginService.authenticate") in kinds
    assert ("method", "svc.LoginService.logout") in kinds


def test_extracts_imports_including_aliased_and_relative(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "x.py").write_text(
        "import os\n"
        "from typing import List, Optional\n"
        "from . import sibling\n"
        "from .sub import thing\n",
        encoding="utf-8",
    )
    (tmp_path / "pkg" / "sibling.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "sub.py").write_text("", encoding="utf-8")

    syms = list(extract_python(tmp_path))
    imports = {s.qualified_name for s in syms if s.kind == "import"}
    assert "os" in imports
    assert "typing.List" in imports
    assert "typing.Optional" in imports
    # `from . import sibling` resolves to "pkg.sibling"
    assert "pkg.sibling" in imports
    # `from .sub import thing` → "pkg.sub.thing"
    assert "pkg.sub.thing" in imports


def test_skips_standard_ignore_dirs(tmp_path: Path) -> None:
    (tmp_path / "src.py").write_text("def a(): pass\n", encoding="utf-8")
    for skip in (".venv", "node_modules", "__pycache__", "build"):
        d = tmp_path / skip
        d.mkdir()
        (d / "ignored.py").write_text("def should_not_appear(): pass\n", encoding="utf-8")

    qnames = {s.qualified_name for s in extract_python(tmp_path) if s.kind == "function"}
    assert "src.a" in qnames
    assert "ignored.should_not_appear" not in qnames


def test_init_py_is_package_root(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text(
        "def setup(): pass\n", encoding="utf-8",
    )
    syms = list(extract_python(tmp_path))
    names = {s.qualified_name for s in syms if s.kind == "function"}
    assert "pkg.setup" in names, names


def test_syntax_error_file_is_silently_skipped(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text("def f(): pass\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("def (\n", encoding="utf-8")
    names = {s.qualified_name for s in extract_python(tmp_path) if s.kind == "function"}
    assert "ok.f" in names
    # The broken file should not crash the extractor; nothing from it
    # is emitted.
    assert not any("broken" in n for n in names)


def test_docstring_truncated_to_300(tmp_path: Path) -> None:
    long = "x" * 500
    (tmp_path / "mod.py").write_text(
        f'"""' + long + '"""\n\ndef f():\n    """' + long + '"""\n    pass\n',
        encoding="utf-8",
    )
    syms = [s for s in extract_python(tmp_path) if s.kind == "function"]
    assert len(syms) == 1
    assert syms[0].docstring_summary is not None
    assert len(syms[0].docstring_summary) <= 300
