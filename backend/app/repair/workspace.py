"""Make a mutable copy of a workspace and apply a unified diff to it.

Both operations are strict about path safety: the diff may only touch
paths that resolve underneath the workspace root (no symlinks, no
``..`` escapes, no absolute paths). A diff that references anything
else is refused before we touch the filesystem.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path


class PatchError(ValueError):
    """Raised when a diff is malformed or escapes the workspace root."""


@dataclass(frozen=True)
class AppliedPatch:
    """Record of a successful apply."""

    workspace: Path
    files_changed: list[str]


def copy_workspace(src: Path, dst_root: Path | None = None) -> Path:
    """Copy ``src`` into a fresh temp directory under ``dst_root`` (or the
    system temp). Returns the destination path. Symlinks are *not* followed
    — a malicious symlink inside the source cannot read host files."""
    src = src.resolve()
    if not src.is_dir():
        raise PatchError(f"workspace source is not a directory: {src}")

    parent = tempfile.mkdtemp(prefix="rizalo-repair-ws-", dir=str(dst_root) if dst_root else None)
    dst = Path(parent) / "workspace"
    shutil.copytree(src, dst, symlinks=False, ignore_dangling_symlinks=True)
    return dst


def apply_unified_diff(workspace: Path, diff_text: str) -> AppliedPatch:
    """Apply ``diff_text`` to files inside ``workspace``.

    This is a deliberately small subset of unified-diff: single-file
    patches with ``--- a/<path>`` / ``+++ b/<path>`` headers and one or
    more ``@@`` hunks per file. Enough for Phase-5 repairs. ``git apply``
    is NOT used — we parse and write ourselves to keep the dependency
    surface small and to control path safety.
    """
    workspace = workspace.resolve()
    hunks = _parse_patch(diff_text)
    if not hunks:
        raise PatchError("no file hunks found in diff")

    changed: list[str] = []
    for file_rel, file_hunks, mode in hunks:
        if mode == "delete":
            target = _safe_target(workspace, file_rel)
            if not target.exists():
                raise PatchError(f"delete targets a missing file: {file_rel}")
            target.unlink()
            changed.append(file_rel)
            continue
        if mode == "create":
            target = _safe_target(workspace, file_rel, must_exist=False)
            if target.exists():
                raise PatchError(f"create targets an existing file: {file_rel}")
            # A create hunk only adds lines; the cursor machinery in
            # _apply_hunks assumes an existing source, so build the body
            # directly from the '+' lines.
            created_lines: list[str] = []
            for h in file_hunks:
                for line in h.lines:
                    if not line or line[0] == " ":
                        # empty / context line in a create is unusual but tolerate it
                        created_lines.append(line[1:] if line else "")
                    elif line[0] == "+":
                        created_lines.append(line[1:])
                    elif line[0] == "-":
                        raise PatchError(f"create hunk for {file_rel} contains '-' line")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(created_lines) + "\n", encoding="utf-8")
            changed.append(file_rel)
            continue

        target = _safe_target(workspace, file_rel)
        if not target.exists():
            raise PatchError(f"patch targets a file that does not exist: {file_rel}")
        original = target.read_text(encoding="utf-8").splitlines(keepends=False)
        patched = _apply_hunks(original, file_hunks, file_rel)
        # Preserve trailing newline if the original had one.
        trailing = "\n" if diff_text.endswith("\n") or _had_trailing_newline(target) else ""
        target.write_text("\n".join(patched) + trailing, encoding="utf-8")
        changed.append(file_rel)

    return AppliedPatch(workspace=workspace, files_changed=changed)


# ---- parsing + application ----


@dataclass(frozen=True)
class _Hunk:
    old_start: int  # 1-based
    old_count: int
    new_start: int
    new_count: int
    lines: list[str]  # each starts with ' ', '+' or '-'


def _parse_patch(text: str) -> list[tuple[str, list[_Hunk], str]]:
    """Returns list of (file_rel, hunks, mode) where mode is
    "modify" | "create" | "delete"."""
    lines = text.splitlines()
    i = 0
    files: list[tuple[str, list[_Hunk], str]] = []
    while i < len(lines):
        if not lines[i].startswith("--- "):
            i += 1
            continue
        if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
            raise PatchError("--- header not followed by +++ header")
        old_raw = lines[i][4:].strip()
        new_raw = lines[i + 1][4:].strip()
        old_path = _strip_prefix(old_raw)
        new_path = _strip_prefix(new_raw)
        if old_raw == "/dev/null":
            mode = "create"
            file_rel = new_path
        elif new_raw == "/dev/null":
            mode = "delete"
            file_rel = old_path
        else:
            mode = "modify"
            file_rel = new_path or old_path
        if not file_rel:
            raise PatchError("empty file path in diff header")
        i += 2

        hunks: list[_Hunk] = []
        while i < len(lines) and lines[i].startswith("@@"):
            header = lines[i]
            i += 1
            old_start, old_count, new_start, new_count = _parse_hunk_header(header)
            body: list[str] = []
            while i < len(lines) and not lines[i].startswith("--- ") and not lines[i].startswith("@@"):
                if lines[i] == r"\ No newline at end of file":
                    i += 1
                    continue
                if not lines[i] or lines[i][0] in (" ", "+", "-"):
                    body.append(lines[i])
                    i += 1
                else:
                    # Something unexpected in the hunk body — stop here.
                    break
            hunks.append(
                _Hunk(
                    old_start=old_start,
                    old_count=old_count,
                    new_start=new_start,
                    new_count=new_count,
                    lines=body,
                )
            )
        if not hunks and mode != "delete":
            raise PatchError(f"file {file_rel!r} declared but has no @@ hunks")
        files.append((file_rel, hunks, mode))
    return files


def _parse_hunk_header(header: str) -> tuple[int, int, int, int]:
    # @@ -oldStart,oldCount +newStart,newCount @@ optional-section-heading
    try:
        rest = header.split("@@")[1].strip()
        left, right = rest.split(" ")[0:2]
        old_start, old_count = _parse_range(left[1:])  # strip '-'
        new_start, new_count = _parse_range(right[1:])  # strip '+'
        return old_start, old_count, new_start, new_count
    except (IndexError, ValueError) as exc:
        raise PatchError(f"malformed hunk header: {header!r}") from exc


def _parse_range(r: str) -> tuple[int, int]:
    if "," in r:
        a, b = r.split(",", 1)
        return int(a), int(b)
    return int(r), 1


def _apply_hunks(original: list[str], hunks: list[_Hunk], file_rel: str) -> list[str]:
    # Walk source and hunks in order, keeping a running cursor on the source.
    out: list[str] = []
    cursor = 0  # 0-based index into `original`
    for h in hunks:
        target = h.old_start - 1  # convert to 0-based
        if target < cursor:
            raise PatchError(f"{file_rel}: overlapping or out-of-order hunks")
        # Copy unchanged content up to the hunk.
        out.extend(original[cursor:target])
        cursor = target
        for line in h.lines:
            if not line:
                # An empty entry is a context line for an empty source line.
                if cursor >= len(original) or original[cursor] != "":
                    raise PatchError(
                        f"{file_rel}: context mismatch at line {cursor + 1}"
                    )
                out.append("")
                cursor += 1
                continue
            tag, content = line[0], line[1:]
            if tag == " ":
                if cursor >= len(original) or original[cursor] != content:
                    raise PatchError(
                        f"{file_rel}: context mismatch at line {cursor + 1}: "
                        f"expected {content!r}, found "
                        f"{original[cursor] if cursor < len(original) else '(eof)'!r}"
                    )
                out.append(content)
                cursor += 1
            elif tag == "-":
                if cursor >= len(original) or original[cursor] != content:
                    raise PatchError(
                        f"{file_rel}: deletion mismatch at line {cursor + 1}"
                    )
                cursor += 1
            elif tag == "+":
                out.append(content)
            else:
                raise PatchError(f"{file_rel}: unknown hunk line tag {tag!r}")
    # Append the tail.
    out.extend(original[cursor:])
    return out


def _strip_prefix(path: str) -> str:
    if path.startswith(("a/", "b/")):
        return path[2:]
    if path == "/dev/null":
        return ""
    return path


def _safe_target(workspace: Path, rel: str, *, must_exist: bool = True) -> Path:
    if not rel or rel.startswith("/") or ".." in rel.replace("\\", "/").split("/"):
        raise PatchError(f"unsafe file path in diff: {rel!r}")

    # Walk each component on the UNRESOLVED path and refuse any symlink along
    # the chain. `.resolve()` follows symlinks, so a plain post-resolve
    # `.is_symlink()` is always False and does nothing. Checking the chain
    # catches a symlinked directory (e.g. src -> /vendor) too, not just a
    # symlinked leaf file.
    candidate_unresolved = workspace / rel
    probe = workspace
    for part in Path(rel).parts:
        probe = probe / part
        if probe.is_symlink():
            raise PatchError(f"patch targets a symlink: {rel!r}")

    candidate = candidate_unresolved.resolve() if candidate_unresolved.exists() else candidate_unresolved
    # Containment check: compare against the workspace, which is already
    # resolved by the caller (apply_unified_diff / create_workspace).
    try:
        # relative_to() on non-resolved candidates: compare commonpath instead.
        resolved_candidate = candidate.resolve() if candidate.exists() else candidate
        workspace_resolved = workspace.resolve()
        resolved_candidate.relative_to(workspace_resolved)
    except ValueError as exc:
        raise PatchError(f"patch escapes workspace: {rel!r}") from exc
    return candidate_unresolved


def _had_trailing_newline(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            f.seek(-1, 2)
            return f.read(1) == b"\n"
    except OSError:
        return False
