"""Phase 6c: import-graph correctness + change-impact selection."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.testing.impact import ImportGraph, build_import_graph, select_tests
from app.testing.paths import is_test_path


def _write(root: Path, rel: str, body: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)


@pytest.fixture()
def tiny_repo(tmp_path: Path) -> Path:
    # src/calc.py <-- tests/test_calc.py
    # src/greet.py <-- tests/test_greet.py (unrelated)
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/calc.py", "def add(a, b):\n    return a + b\n")
    _write(tmp_path, "src/greet.py", "def hello():\n    return 'hi'\n")
    _write(tmp_path, "tests/__init__.py", "")
    _write(
        tmp_path,
        "tests/test_calc.py",
        "from src.calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
    )
    _write(
        tmp_path,
        "tests/test_greet.py",
        "from src.greet import hello\n\ndef test_hello():\n    assert hello() == 'hi'\n",
    )
    return tmp_path


def test_build_graph_captures_import_edges(tiny_repo: Path) -> None:
    g = build_import_graph(tiny_repo)
    assert "src/calc.py" in g.imports
    assert "tests/test_calc.py" in g.imports
    # tests/test_calc.py imports src.calc -> edge points at src/calc.py
    assert "src/calc.py" in g.imports["tests/test_calc.py"]
    assert "src/greet.py" not in g.imports["tests/test_calc.py"]


def test_select_runs_only_affected_tests(tiny_repo: Path) -> None:
    g = build_import_graph(tiny_repo)
    selected, fallback = select_tests(g, ["src/calc.py"])
    assert fallback is None
    assert selected == ["tests/test_calc.py"]


def test_select_includes_the_test_file_when_it_itself_changes(tiny_repo: Path) -> None:
    g = build_import_graph(tiny_repo)
    selected, fallback = select_tests(g, ["tests/test_greet.py"])
    assert fallback is None
    assert selected == ["tests/test_greet.py"]


def test_select_transitive_closure(tmp_path: Path) -> None:
    # src/deep.py <-- src/mid.py <-- tests/test_mid.py
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/deep.py", "VALUE = 1\n")
    _write(tmp_path, "src/mid.py", "from src.deep import VALUE\n")
    _write(tmp_path, "tests/__init__.py", "")
    _write(
        tmp_path,
        "tests/test_mid.py",
        "from src.mid import VALUE\n\ndef test_v():\n    assert VALUE == 1\n",
    )
    g = build_import_graph(tmp_path)
    selected, fallback = select_tests(g, ["src/deep.py"])
    assert fallback is None
    assert selected == ["tests/test_mid.py"]


def test_select_falls_back_on_non_python_change(tiny_repo: Path) -> None:
    g = build_import_graph(tiny_repo)
    selected, fallback = select_tests(g, ["pyproject.toml"])
    assert selected == []
    assert fallback is not None and "non-python" in fallback


def test_select_falls_back_on_dynamic_import(tmp_path: Path) -> None:
    _write(tmp_path, "src/__init__.py", "")
    _write(
        tmp_path,
        "src/plugins.py",
        "import importlib\n"
        "\n"
        "def load(name):\n"
        "    return importlib.import_module(name)\n",
    )
    _write(tmp_path, "tests/__init__.py", "")
    _write(
        tmp_path,
        "tests/test_plugins.py",
        "from src.plugins import load\n\n"
        "def test_x():\n    assert callable(load)\n",
    )
    g = build_import_graph(tmp_path)
    assert "src/plugins.py" in g.unsafe
    # Change the dynamic file itself -> full suite fallback.
    selected, fallback = select_tests(g, ["src/plugins.py"])
    assert selected == []
    assert fallback is not None and "dynamic" in fallback


def test_select_falls_back_when_closure_crosses_unsafe(tmp_path: Path) -> None:
    # src/leaf.py is imported by src/plugins.py (dynamic). A change to
    # leaf transitively reaches an unsafe file via the reverse graph,
    # so we must run the whole suite.
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/leaf.py", "A = 1\n")
    _write(
        tmp_path,
        "src/plugins.py",
        "import importlib\n"
        "from src.leaf import A\n"
        "\n"
        "def load(name):\n"
        "    return importlib.import_module(name)\n",
    )
    _write(tmp_path, "tests/__init__.py", "")
    _write(tmp_path, "tests/test_leaf.py", "from src.leaf import A\n")
    g = build_import_graph(tmp_path)
    selected, fallback = select_tests(g, ["src/leaf.py"])
    assert selected == []
    assert fallback is not None and "unsafe" in fallback


def test_select_handles_syntax_errors_as_unsafe(tmp_path: Path) -> None:
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/broken.py", "def this is not valid python(\n")
    g = build_import_graph(tmp_path)
    assert "src/broken.py" in g.unsafe


def test_build_graph_skips_venv_and_vendored_dirs(tmp_path: Path) -> None:
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/mod.py", "x = 1\n")
    # These should all be ignored.
    _write(tmp_path, ".venv/lib/site-packages/foo.py", "import importlib\n")
    _write(tmp_path, "node_modules/thing/wat.py", "import os\n")
    _write(tmp_path, "__pycache__/garbage.py", "x\n")
    _write(tmp_path, "build/intermediate.py", "x\n")
    g = build_import_graph(tmp_path)
    assert "src/mod.py" in g.imports
    assert ".venv/lib/site-packages/foo.py" not in g.imports
    assert "node_modules/thing/wat.py" not in g.imports
    assert "__pycache__/garbage.py" not in g.imports
    assert "build/intermediate.py" not in g.imports


def test_select_catches_removed_file_via_before_graph(tmp_path: Path) -> None:
    """Before: tests/test_x.py imports src.bridge which re-exports from
    src.target. Patch deletes src.bridge. After-graph alone would miss
    the test (test imports a now-missing file), but the before-graph
    sees the edge and the test is selected."""
    # BEFORE workspace
    before = tmp_path / "before"
    before.mkdir()
    _write(before, "src/__init__.py", "")
    _write(before, "src/target.py", "VAL = 1\n")
    _write(before, "src/bridge.py", "from src.target import VAL\n")
    _write(before, "tests/__init__.py", "")
    _write(before, "tests/test_x.py", "from src.bridge import VAL\n")

    # AFTER workspace: bridge is gone.
    after = tmp_path / "after"
    after.mkdir()
    _write(after, "src/__init__.py", "")
    _write(after, "src/target.py", "VAL = 1\n")
    _write(after, "tests/__init__.py", "")
    _write(after, "tests/test_x.py", "from src.bridge import VAL\n")

    before_g = build_import_graph(before)
    after_g = build_import_graph(after)

    # Using AFTER graph only — the test would be MISSED (the bridge
    # edge no longer exists post-patch).
    after_only, _ = select_tests(after_g, ["src/bridge.py"])
    assert after_only == []

    # Using BOTH graphs — the test IS caught via the before edge.
    both, fallback = select_tests([before_g, after_g], ["src/bridge.py"])
    assert fallback is None
    assert both == ["tests/test_x.py"]


def test_is_test_path_module_is_shared() -> None:
    assert is_test_path("tests/test_x.py")
    assert is_test_path("a/conftest.py")
    assert not is_test_path("src/calc.py")
