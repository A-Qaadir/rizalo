# Multi-stage build.
#
# Stage 1 (builder) has the Python toolchain and the dev headers; it
# compiles wheels into /wheels. Stage 2 (runtime) copies those
# wheels, installs them, and NEVER sees the compiler. Smaller image,
# smaller surface.
#
# The base image is pinned by digest (not just by the floating
# "3.12-slim" tag) so a surprise upstream rebuild can't change what
# this Dockerfile actually builds. Refresh with:
#   bash scripts/pin_base_images.sh
# See docs/deployment/image-pins.md for the policy.

# python:3.12-slim — refreshed 2026-12-31
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Build deps only. libpq-dev is needed by psycopg[binary]'s build
# path if the binary wheel is unavailable for a given arch.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip \
    && pip wheel --wheel-dir=/wheels .


# -----------------------------------------------------------------------------
# Same digest as the builder: the runtime stage must not pick up a
# newer Python patch than the stage we built the wheels against.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000 \
    WORKERS=1 \
    SKIP_MIGRATIONS=0

# Runtime deps only. libpq5 is the shared library psycopg needs at
# RUNTIME; no -dev, no compiler.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 curl tini \
    && rm -rf /var/lib/apt/lists/*

# Non-root user with a fixed uid so bind-mounted volumes (if any) are
# predictable across hosts.
RUN groupadd --system --gid 10001 rizalo \
    && useradd --system --uid 10001 --gid rizalo --home-dir /app --shell /sbin/nologin rizalo

WORKDIR /app

# Install the pre-built wheels; nothing to compile at runtime.
#
# Two-step install:
#   1. Fetch setuptools from PyPI. python:3.12-slim does NOT ship
#      with setuptools as of recent builds, so pip needs it available
#      to consume the project's build-system.requires. This is the
#      ONE network fetch during image build; setuptools has no
#      project-code dependency and is small.
#   2. Install the project from local wheels with --no-index so pip
#      cannot go to PyPI for anything else, and --no-build-isolation
#      so it uses the setuptools we just installed.
COPY --from=builder /wheels /wheels
COPY pyproject.toml ./
RUN pip install --no-cache-dir "setuptools>=68" \
    && pip install --no-index --no-build-isolation --find-links=/wheels . \
    && rm -rf /wheels

# Application source. Keep the entrypoint executable.
COPY --chown=rizalo:rizalo app ./app
COPY --chown=rizalo:rizalo alembic ./alembic
COPY --chown=rizalo:rizalo alembic.ini ./alembic.ini
COPY --chown=rizalo:rizalo scripts/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

USER rizalo

EXPOSE 8000

# Container-level healthcheck. The orchestrator can lean on this
# directly; app/routers/health.py owns the response.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail --silent --show-error "http://127.0.0.1:${PORT}/healthz" || exit 1

# tini reaps zombies and forwards SIGTERM cleanly to uvicorn's
# workers, so an orchestrator's graceful-shutdown signal actually
# propagates.
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD ["serve"]
