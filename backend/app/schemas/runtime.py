"""Pydantic schemas for runtime intel endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IngestKeyCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=128)


class IngestKeyOut(BaseModel):
    id: UUID
    label: str
    key_prefix: str
    revoked_at: datetime | None
    created_at: datetime
    last_used_at: datetime | None


class IngestKeyMinted(IngestKeyOut):
    # Shown ONCE at creation time only; subsequent reads return IngestKeyOut
    # without this field.
    raw_key: str


class RuntimeSpanOut(BaseModel):
    id: UUID
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: str
    status_code: str
    status_message: str | None
    start_unix_nano: int
    end_unix_nano: int
    service_name: str | None
    attributes: dict
    received_at: datetime


class OtlpIngestResponse(BaseModel):
    accepted: int
