"""Pydantic DTOs for repository endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RepositoryCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=10, max_length=1024)


class RepositoryOut(BaseModel):
    id: UUID
    tenant_id: UUID
    slug: str
    display_name: str
    url: str
    default_branch: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class CloneRequest(BaseModel):
    branch: str | None = Field(default=None, max_length=255)


class RevisionOut(BaseModel):
    id: UUID
    commit_sha: str
    branch: str
    fetched_at: datetime

    model_config = {"from_attributes": True}


class TreeOut(BaseModel):
    commit_sha: str
    entries: list[str]
    truncated: bool
