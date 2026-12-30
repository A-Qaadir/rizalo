"""HTTP metrics middleware.

Records one counter + one histogram observation per request. The
`path` label is the FastAPI ROUTE TEMPLATE (e.g.
`/repositories/{repository_id}/release-decisions`), never the raw
path, so cardinality stays bounded no matter how many tenants or
repos there are.
"""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.observability.metrics import (
    http_request_duration_seconds,
    http_requests_total,
    rate_limit_hits_total,
)


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - started

        path = _template(request)
        method = request.method
        status = str(response.status_code)

        http_requests_total.labels(method=method, path=path, status=status).inc()
        http_request_duration_seconds.labels(method=method, path=path).observe(duration)
        if response.status_code == 429:
            rate_limit_hits_total.labels(route=path).inc()
        return response


def _template(request: Request) -> str:
    """Return the matched FastAPI route template, or "unmatched" if
    the request did not match a route (404s to unknown paths)."""
    route = request.scope.get("route")
    if route is not None and hasattr(route, "path"):
        return route.path
    return "unmatched"
