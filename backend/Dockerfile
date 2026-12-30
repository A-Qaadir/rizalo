# Multi-stage build.
#
# Stage 1 (builder) has the Python toolchain and the dev headers; it
# compiles wheels into /wheels. Stage 2 (runtime) copies those
# wheels, installs them, and NEVER sees the compiler. Smaller image,
# smaller surface.

ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim AS builder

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
FROM python:${PYTHON_VERSION}-slim AS runtime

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
COPY --from=builder /wheels /wheels
COPY pyproject.toml ./
RUN pip install --no-index --find-links=/wheels . \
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
