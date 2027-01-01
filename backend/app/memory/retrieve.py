"""Memory retrieval service.

PostgreSQL FTS first: a generated `tsvector` column (title weight A,
body weight B, payload::text weight C) + a GIN index. `ts_rank_cd` on
`plainto_tsquery('english', q)` gives us relevance-ranked results in
one round-trip. No application-side scoring, no extra dependency.

pgvector stays gated on a benchmark justification per CLAUDE.md \u00a76.
When that measurement arrives, this module grows a semantic path next
to the lexical one; the lexical path remains the deterministic baseline.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import structlog
from sqlalchemy import and_, column, desc, func, literal, select
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Session

from app.models.repair import MemoryEntry

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class MemorySearchResult:
    entry: MemoryEntry
    rank: float  # ts_rank_cd, or 0 when no query was supplied


class MemoryRetriever:
    """Tenant-scoped lexical search over memory_entries. Every method
    is bounded by the tenant_id passed in \u2014 no cross-tenant read is
    possible from this surface."""

    MAX_LIMIT = 100

    def __init__(self, session: Session) -> None:
        self._session = session

    def search(
        self,
        *,
        tenant_id: UUID,
        repository_id: UUID,
        query: str | None = None,
        kind: str | None = None,
        verdict: str | None = None,
        limit: int = 25,
    ) -> list[MemorySearchResult]:
        limit = max(1, min(limit, self.MAX_LIMIT))

        wheres = [
            MemoryEntry.tenant_id == tenant_id,
            MemoryEntry.repository_id == repository_id,
        ]
        if kind is not None:
            wheres.append(MemoryEntry.kind == kind)
        if verdict is not None:
            # Verdict lives in JSONB payload. Use the jsonb ->> text
            # operator through SQLAlchemy's bind to stay parameterised.
            wheres.append(sql_text("payload ->> 'verdict' = :verdict").bindparams(verdict=verdict))

        if query:
            # Parameterised FTS using SQLAlchemy func and the @@ operator.
            # plainto_tsquery sanitises operator characters itself, so no
            # escape-by-hand is needed.
            search_vec = column("search_vec", type_=TSVECTOR)
            tsquery = func.plainto_tsquery("english", query)
            rank_expr = func.ts_rank_cd(search_vec, tsquery).label("rank")
            stmt = (
                select(MemoryEntry, rank_expr)
                .where(
                    and_(
                        MemoryEntry.tenant_id == tenant_id,
                        MemoryEntry.repository_id == repository_id,
                        search_vec.op("@@")(tsquery),
                        *([MemoryEntry.kind == kind] if kind is not None else []),
                        *([sql_text("payload ->> 'verdict' = :verdict").bindparams(verdict=verdict)]
                          if verdict is not None else []),
                    )
                )
                .order_by(desc("rank"), desc(MemoryEntry.created_at))
                .limit(limit)
            )
        else:
            stmt = (
                select(MemoryEntry, literal(0.0).label("rank"))
                .where(and_(*wheres))
                .order_by(desc(MemoryEntry.created_at))
                .limit(limit)
            )

        rows = self._session.execute(stmt).all()
        results = [MemorySearchResult(entry=r[0], rank=float(r[1])) for r in rows]
        logger.info(
            "memory_search",
            tenant_id=str(tenant_id),
            repository_id=str(repository_id),
            query=(query or "")[:64],
            hits=len(results),
        )
        # ADR-0004 trigger metric: did any top-5 hit's title share a
        # keyword with the query? "no" is the signal pgvector would
        # improve. Only recorded when the caller supplied a query.
        if query:
            from app.observability.metrics import memory_search_queries_total
            q_tokens = {t.lower() for t in query.split() if len(t) >= 3}
            matched = any(
                q_tokens & {t.lower() for t in r.entry.title.split() if len(t) >= 3}
                for r in results[:5]
            ) if q_tokens else False
            memory_search_queries_total.labels(
                keyword_match="yes" if matched else "no"
            ).inc()
        return results


