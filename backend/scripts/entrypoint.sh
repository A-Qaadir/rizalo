#!/bin/sh
# Container entrypoint.
#
# Commands:
#   serve        run DB migrations (unless SKIP_MIGRATIONS=1) then
#                start uvicorn with WORKERS workers behind a proxy
#                (use --proxy-headers so the real client IP survives).
#   migrate      run `alembic upgrade head` and exit 0. Use this
#                shape as a one-shot k8s Job to migrate without
#                taking the serving pod's identity.
#   anything-else exec that command verbatim (so `docker run ... bash`
#                 still works for debugging).
#
# SKIP_MIGRATIONS=1 is the switch for deployments where a separate
# migrate job is responsible and the serving pods must not race it.

set -eu

CMD="${1:-serve}"

run_migrations() {
    echo "[entrypoint] running alembic upgrade head"
    alembic upgrade head
}

case "${CMD}" in
    serve)
        if [ "${SKIP_MIGRATIONS:-0}" = "1" ]; then
            echo "[entrypoint] SKIP_MIGRATIONS=1 — not running alembic"
        else
            run_migrations
        fi

        WORKERS="${WORKERS:-1}"
        PORT="${PORT:-8000}"
        echo "[entrypoint] starting uvicorn (workers=${WORKERS} port=${PORT})"
        # --proxy-headers so X-Forwarded-For/Proto from the reverse
        # proxy are honoured; --forwarded-allow-ips=* trusts them
        # because the container is not reachable from outside the
        # service mesh (operator must enforce this network boundary).
        exec uvicorn app.main:app \
            --host 0.0.0.0 \
            --port "${PORT}" \
            --workers "${WORKERS}" \
            --proxy-headers \
            --forwarded-allow-ips '*' \
            --access-log
        ;;
    migrate)
        run_migrations
        ;;
    *)
        exec "$@"
        ;;
esac
