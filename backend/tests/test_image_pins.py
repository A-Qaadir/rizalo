"""Phase 9b \u2014 base-image pin shape lint.

Catches the mistake of adding a new base-image reference without a
@sha256 pin, or of dropping a pin from an existing one. Runs locally
and in CI; no Docker required.

See docs/deployment/image-pins.md for the pin policy.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


DOCKERFILE_FROM = re.compile(r"^\s*FROM\s+(\S+)", re.MULTILINE)
COMPOSE_IMAGE = re.compile(r"^\s*image:\s*(\S+)", re.MULTILINE)
PINNED_SHA256 = re.compile(r"@sha256:[0-9a-f]{64}$")


def _collect_image_refs() -> list[tuple[Path, str]]:
    """Return every (file, image-ref) pair we care about across the
    tree. Deliberately narrow \u2014 the CI matrix and the sample
    workflow are out of scope (CI uses `uses: actions/...@sha` for
    actions, image-digest is a separate concern)."""
    pairs: list[tuple[Path, str]] = []

    dockerfile = REPO_ROOT / "backend" / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    for m in DOCKERFILE_FROM.finditer(text):
        pairs.append((dockerfile, m.group(1)))

    for compose in (
        REPO_ROOT / "infrastructure" / "compose" / "docker-compose.yml",
        REPO_ROOT / "infrastructure" / "compose" / "docker-compose.prod.yml",
    ):
        text = compose.read_text(encoding="utf-8")
        for m in COMPOSE_IMAGE.finditer(text):
            pairs.append((compose, m.group(1)))

    return pairs


def test_every_base_image_is_pinned_by_digest() -> None:
    """A FROM or `image:` without `@sha256:…` is a supply-chain hole:
    the same tag can resolve to different bytes on different days.
    The policy is in docs/deployment/image-pins.md; refresh digests
    with `scripts/pin_base_images.sh`."""
    pairs = _collect_image_refs()
    assert pairs, "no image references found; the collector is broken"

    unpinned = [
        (str(p.relative_to(REPO_ROOT)).replace("\\", "/"), ref)
        for p, ref in pairs
        if not PINNED_SHA256.search(ref)
    ]
    if unpinned:
        msg = "\n".join(f"  {f}: {ref}" for f, ref in unpinned)
        pytest.fail(
            "the following base images are not @sha256-pinned \u2014 run "
            "`bash scripts/pin_base_images.sh` and review the diff:\n" + msg
        )


def test_dockerfile_builder_and_runtime_share_a_digest() -> None:
    """A different runtime digest than the builder's would let the
    runtime stage pick up a newer Python patch than the one our
    wheels were built against. Belt-and-suspenders check."""
    dockerfile = REPO_ROOT / "backend" / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    froms = DOCKERFILE_FROM.findall(text)
    # Phase 9b has exactly two FROM lines; adjust this test if that
    # ever changes.
    assert len(froms) == 2, f"expected 2 FROM lines, found {len(froms)}"
    assert froms[0] == froms[1], (
        f"builder and runtime FROMs differ:\n  {froms[0]}\n  {froms[1]}"
    )
