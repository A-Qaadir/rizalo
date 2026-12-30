"""/metrics endpoint.

Protected by a shared-secret env var (METRICS_TOKEN). An unset env
var means the endpoint is 404 — we never want to surface a wide-open
metrics page in production by accident. Local dev that wants to
curl metrics sets METRICS_TOKEN=any-value and passes it as
`Authorization: Bearer <value>`.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import Response

from app.observability.metrics import render_metrics

router = APIRouter(tags=["observability"])


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(authorization: str | None = Header(default=None)) -> Response:
    expected = os.environ.get("METRICS_TOKEN")
    if not expected:
        # Deliberately 404: an empty env var means "metrics are not
        # exposed here". Prevents accidental disclosure in default
        # deployments.
        raise HTTPException(status_code=404, detail="metrics not available")
    if not authorization:
        raise HTTPException(status_code=401, detail="metrics requires bearer")
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or parts[1].strip() != expected:
        raise HTTPException(status_code=401, detail="invalid metrics token")

    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)
