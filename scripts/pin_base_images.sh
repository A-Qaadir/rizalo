#!/usr/bin/env bash
# Refresh the SHA256 pins for every base image this project depends on.
#
# Writes updated `@sha256:…` digests into:
#   backend/Dockerfile
#   infrastructure/compose/docker-compose.yml
#   infrastructure/compose/docker-compose.prod.yml
#
# No Docker required — talks to Docker Hub's registry API directly so
# this works in CI and on a developer machine without a daemon.
#
# Usage:   bash scripts/pin_base_images.sh
# Verify:  git diff   (nothing changes if everything is already current)
#
# Pin policy (docs/deployment/image-pins.md):
#   - Every `FROM` and compose `image:` MUST reference a specific
#     @sha256 digest alongside the human-readable tag.
#   - Refresh when: a security advisory lands, we rebase on a new
#     base-image minor, or quarterly (whichever comes first).
#   - Never silently bump a pin in an unrelated PR.

set -euo pipefail

IMAGES=(
    "library/python:3.12-slim"
    "library/postgres:16-alpine"
    "library/redis:7-alpine"
)

resolve_digest() {
    local repo_tag="$1"
    local repo="${repo_tag%:*}"
    local tag="${repo_tag#*:}"
    local token
    token=$(curl -sf "https://auth.docker.io/token?service=registry.docker.io&scope=repository:${repo}:pull" \
        | python -c "import json,sys;print(json.load(sys.stdin)['token'])")
    curl -sf -I \
        -H "Authorization: Bearer ${token}" \
        -H "Accept: application/vnd.oci.image.index.v1+json" \
        -H "Accept: application/vnd.docker.distribution.manifest.list.v2+json" \
        "https://registry-1.docker.io/v2/${repo}/manifests/${tag}" \
        | tr -d '\r' \
        | awk 'tolower($1) == "docker-content-digest:" { print $2 }'
}

# Replace every occurrence of `<name>:<tag>` (optionally followed by an
# existing `@sha256:…`) with `<name>:<tag>@<new_digest>`.
replace_pin() {
    local file="$1" name_tag="$2" digest="$3"
    local pattern="${name_tag//./\\.}"
    # Linux sed and macOS sed differ on -i; use a temp file.
    python - "$file" "$name_tag" "$digest" <<'PY'
import re, sys
file, name_tag, digest = sys.argv[1], sys.argv[2], sys.argv[3]
with open(file, encoding="utf-8") as f:
    text = f.read()
# Match the human tag plus any existing @sha256:... and rewrite both.
pattern = re.escape(name_tag) + r"(@sha256:[0-9a-f]{64})?"
new = f"{name_tag}@{digest}"
text, n = re.subn(pattern, new, text)
if n == 0:
    print(f"warn: {name_tag} not found in {file}", file=sys.stderr)
else:
    with open(file, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"  {file}: pinned {n} reference(s) to {digest}")
PY
}

TARGETS=(
    "backend/Dockerfile"
    "infrastructure/compose/docker-compose.yml"
    "infrastructure/compose/docker-compose.prod.yml"
)

for image in "${IMAGES[@]}"; do
    # library/python:3.12-slim -> python:3.12-slim (the form that appears
    # in Dockerfiles and compose files).
    short="${image#library/}"
    echo "Resolving ${short}..."
    digest=$(resolve_digest "$image")
    if [ -z "${digest}" ]; then
        echo "ERROR: could not resolve digest for ${image}" >&2
        exit 1
    fi
    for target in "${TARGETS[@]}"; do
        if [ -f "${target}" ]; then
            replace_pin "${target}" "${short}" "${digest}"
        fi
    done
done

echo
echo "Done. Review with: git diff ${TARGETS[*]}"
