"""Runtime intel service — ingest key management + span insertion."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.runtime import RuntimeIngestKey, RuntimeSpan
from app.runtime.otlp import ParsedSpan
from app.runtime.redaction import redact_attributes, redact_events

logger = structlog.get_logger(__name__)

# Keys look like `rzlo_<32 url-safe chars>` — the prefix helps users
# recognise RIZALO keys in log output and makes the leaked-key search
# problem easier for GitHub's secret scanning (if we ever register the
# pattern).
_KEY_PREFIX = "rzlo_"


@dataclass(frozen=True)
class MintedKey:
    id: UUID
    raw: str  # shown ONCE — never stored, never logged
    display_prefix: str


class IngestKeyService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def mint(
        self,
        *,
        tenant_id: UUID,
        repository_id: UUID,
        label: str,
    ) -> MintedKey:
        raw = _KEY_PREFIX + secrets.token_urlsafe(24)
        key_hash = _hash(raw)
        key_prefix = raw[: len(_KEY_PREFIX) + 8]
        row = RuntimeIngestKey(
            tenant_id=tenant_id,
            repository_id=repository_id,
            label=label[:128],
            key_hash=key_hash,
            key_prefix=key_prefix,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        logger.info(
            "ingest_key_minted",
            key_id=str(row.id),
            repository_id=str(repository_id),
            prefix=key_prefix,
        )
        return MintedKey(id=row.id, raw=raw, display_prefix=key_prefix)

    def resolve(self, raw_key: str) -> RuntimeIngestKey | None:
        """Return the live key record for this raw key, or None if the
        key is unknown or revoked. Constant-time comparison is handled
        implicitly by the hash lookup."""
        if not raw_key or not raw_key.startswith(_KEY_PREFIX):
            return None
        key_hash = _hash(raw_key)
        row = (
            self._session.execute(
                select(RuntimeIngestKey).where(RuntimeIngestKey.key_hash == key_hash)
            )
            .scalars()
            .first()
        )
        if row is None or row.revoked_at is not None:
            return None
        return row

    def touch(self, key: RuntimeIngestKey) -> None:
        key.last_used_at = datetime.now(timezone.utc)
        self._session.commit()


class SpanIngestService:
    # Reject payloads containing more spans than this in a single request.
    # Real OTel batchers already split by this ballpark.
    MAX_SPANS_PER_BATCH = 2000

    def __init__(self, session: Session) -> None:
        self._session = session

    def ingest(
        self,
        *,
        repository: Repository,
        spans: list[ParsedSpan],
        mark_key_used: RuntimeIngestKey | None = None,
    ) -> int:
        if len(spans) > self.MAX_SPANS_PER_BATCH:
            raise ValueError(
                f"batch has {len(spans)} spans; max is {self.MAX_SPANS_PER_BATCH}"
            )
        for s in spans:
            # Redact attribute payloads on ingest — original values never
            # enter long-term storage. See app/runtime/redaction.py.
            self._session.add(
                RuntimeSpan(
                    tenant_id=repository.tenant_id,
                    repository_id=repository.id,
                    trace_id=s.trace_id,
                    span_id=s.span_id,
                    parent_span_id=s.parent_span_id,
                    name=s.name,
                    kind=s.kind,
                    status_code=s.status_code,
                    status_message=_redact_text(s.status_message),
                    start_unix_nano=s.start_unix_nano,
                    end_unix_nano=s.end_unix_nano,
                    service_name=s.service_name,
                    resource=redact_attributes(s.resource),
                    attributes=redact_attributes(s.attributes),
                    events=redact_events(s.events),
                )
            )
        # Fold the key's last_used_at into the SAME transaction so a busy
        # ingestor incurs one commit per batch, not two.
        if mark_key_used is not None:
            mark_key_used.last_used_at = datetime.now(timezone.utc)
        self._session.commit()
        logger.info(
            "spans_ingested",
            repository_id=str(repository.id),
            count=len(spans),
        )
        return len(spans)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _redact_text(text: str | None) -> str | None:
    if text is None:
        return None
    # Re-use the attribute scrubber to catch bearer tokens / api keys
    # that landed in an error message.
    return next(iter(redact_attributes({"__scalar__": text}).values()))
