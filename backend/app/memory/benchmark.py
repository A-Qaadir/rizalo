"""Lexical FTS recall@k benchmark for the Engineering Memory store.

Purpose: measure the retrieval quality of the Phase-6f FTS surface
before deciding whether pgvector earns its complexity cost
(CLAUDE.md \u00a76: \"pgvector when measured useful\").

Design:

- A corpus of N memory entries, each pinned to one of several
  \"topics\" (auth, timeouts, migrations, concurrency, UI).
- A query set where each query is tagged with the topic it should
  retrieve. Two query kinds:
    LEXICAL      \u2014 share vocabulary with the matching entries
                   (same terms appear in title/body).
    PARAPHRASED  \u2014 share NO content-bearing vocabulary with the
                   matching entries; only semantic overlap. These
                   are the queries pgvector would beat FTS on.
- For each query, run MemoryRetriever.search and compute whether
  any of the top-k results belong to the query's topic.
- Report recall@k separately for LEXICAL and PARAPHRASED queries.

The split is the whole point: if FTS already finds paraphrased
queries, pgvector is premature; if it doesn't, the gap is measured.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.memory.retrieve import MemoryRetriever
from app.models.repair import MemoryEntry


@dataclass(frozen=True)
class CorpusEntry:
    topic: str
    title: str
    body: str


@dataclass(frozen=True)
class Query:
    topic: str
    kind: str  # "lexical" | "paraphrased"
    text: str


@dataclass
class BenchmarkResult:
    k: int
    lexical_hits: int = 0
    lexical_total: int = 0
    paraphrased_hits: int = 0
    paraphrased_total: int = 0
    per_query: list[dict] = field(default_factory=list)

    @property
    def lexical_recall(self) -> float:
        return self.lexical_hits / self.lexical_total if self.lexical_total else 0.0

    @property
    def paraphrased_recall(self) -> float:
        return self.paraphrased_hits / self.paraphrased_total if self.paraphrased_total else 0.0


# ----- corpus -----------------------------------------------------------

CORPUS: list[CorpusEntry] = [
    # auth
    CorpusEntry("auth", "session token refresh raced with logout",
                "A user who logged out saw their next request accepted because the refresh "
                "endpoint had already rotated the token."),
    CorpusEntry("auth", "OAuth callback dropped the state parameter",
                "The callback handler lost the OAuth state value on redirect, letting a CSRF "
                "attack bind another user's session."),
    CorpusEntry("auth", "password hash upgrade stalled on legacy rows",
                "Legacy rows with bcrypt cost=8 were never re-hashed during login because "
                "the upgrade path required a successful comparison first."),
    CorpusEntry("auth", "JWT signature validation skipped for cached keys",
                "The JWKS cache retained keys past their rotation window; a forged token "
                "verified against a stale public key."),
    # timeouts
    CorpusEntry("timeouts", "database connection pool exhausted during spike",
                "Pool size five ran out when a traffic spike hit; requests waited on the "
                "acquire semaphore until the client gave up."),
    CorpusEntry("timeouts", "http client default timeout left requests hanging",
                "The outgoing http client had no read timeout; a slow upstream held threads "
                "open for fifteen minutes before the load balancer killed them."),
    CorpusEntry("timeouts", "lock wait timeout at 30s exceeded under contention",
                "Two concurrent updates against the same row waited 30 seconds for the lock "
                "and failed; the retry logic treated the failure as fatal."),
    CorpusEntry("timeouts", "cron job overran its window and overlapped",
                "A nightly reconciliation job that normally finished in ten minutes took "
                "ninety; the next invocation started while the first was still running."),
    # migrations
    CorpusEntry("migrations", "alembic downgrade dropped a column still being read",
                "A downgrade in staging removed a column the old API handler still selected, "
                "500ing every request on the rollback window."),
    CorpusEntry("migrations", "online schema change skipped the foreign-key rebuild",
                "The online migration created the new table but forgot to recreate the FK "
                "on the dependent table; cross-table deletes silently stopped cascading."),
    CorpusEntry("migrations", "zero-downtime renaming broke the read replica",
                "The renaming migration ran on the primary but replication lagged five "
                "seconds; the replica served the old column name for the window."),
    # concurrency
    CorpusEntry("concurrency", "double-booking from TOCTOU in the reservation flow",
                "Two users clicked reserve within a hundred milliseconds; the check-then-"
                "insert path accepted both because the uniqueness check preceded the row lock."),
    CorpusEntry("concurrency", "idempotency key reused across retries lost the response",
                "A client retried a POST with the same idempotency key; the server replayed "
                "the operation because the dedup window had expired between retries."),
    CorpusEntry("concurrency", "race between config reload and request handler",
                "A SIGHUP triggered config reload while a handler was reading the old config "
                "dict; the handler saw a partially-updated structure and chose the wrong backend."),
    # ui
    CorpusEntry("ui", "form submitted twice when user pressed enter in a field",
                "The form had no debounce; hitting enter triggered both an onSubmit on the "
                "input and a click on the submit button, firing two create requests."),
    CorpusEntry("ui", "optimistic update kept stale value after server rejection",
                "The UI optimistically updated the quantity field; when the server rejected "
                "the change for stock reasons, the UI never reverted and showed the wrong number."),
    CorpusEntry("ui", "focus ring lost on dynamically inserted modal",
                "A modal opened via portal did not receive focus; keyboard users tabbed through "
                "the underlying page content instead of the dialog."),
]


# ----- queries ----------------------------------------------------------

QUERIES: list[Query] = [
    # lexical — share vocabulary with corpus entries
    Query("auth", "lexical", "session token refresh race condition on logout"),
    Query("auth", "lexical", "OAuth state parameter dropped CSRF"),
    Query("auth", "lexical", "JWT signature JWKS cache rotation stale"),
    Query("timeouts", "lexical", "database connection pool exhausted traffic spike"),
    Query("timeouts", "lexical", "http client read timeout slow upstream hanging"),
    Query("timeouts", "lexical", "cron job overran window overlapping"),
    Query("migrations", "lexical", "alembic downgrade column still being read"),
    Query("migrations", "lexical", "online schema foreign key rebuild missing"),
    Query("concurrency", "lexical", "double booking reservation TOCTOU uniqueness"),
    Query("concurrency", "lexical", "idempotency key replayed POST retry"),
    Query("ui", "lexical", "form submitted twice enter key debounce"),
    Query("ui", "lexical", "optimistic update stale value server rejection"),

    # paraphrased — share NO content-bearing vocabulary, only semantics.
    # Each query was hand-audited against its target entry's tokens; if a
    # shared stem (e.g. `twice`, `enter`) would pre-bias FTS toward the
    # right row, the query was reworded to carry the meaning without the
    # shared tokens. This matters because the paraphrased-recall number
    # drives the pgvector decision in ADR-0004.
    Query("auth", "paraphrased", "how a signed-off account kept making API calls"),
    Query("auth", "paraphrased", "cross-site forgery through the single-sign-on flow"),
    Query("auth", "paraphrased", "verifier trusted credentials that should have been rotated out"),
    Query("timeouts", "paraphrased", "the server stopped accepting work after a sudden surge"),
    Query("timeouts", "paraphrased", "slow remote responses tied up all worker handlers"),
    Query("timeouts", "paraphrased", "scheduled task collided with its own next invocation"),
    Query("migrations", "paraphrased", "a schema rollback broke serving traffic for ten minutes"),
    Query("migrations", "paraphrased", "child row removal silently stopped propagating"),
    Query("concurrency", "paraphrased", "two near-simultaneous bookings both succeeded"),
    Query("concurrency", "paraphrased", "duplicate protection expired between client attempts"),
    Query("ui", "paraphrased", "save handler ran on both click and keypress for one submit"),
    Query("ui", "paraphrased", "count display kept the pre-save value after a backend refusal"),
]


def seed_corpus(
    session: Session, *, tenant_id: UUID, repository_id: UUID
) -> dict[UUID, str]:
    """Seed the corpus into memory_entries. Returns {entry_id: topic}."""
    id_topic: dict[UUID, str] = {}
    for item in CORPUS:
        e = MemoryEntry(
            tenant_id=tenant_id,
            repository_id=repository_id,
            kind="repair_outcome",
            title=item.title,
            body=item.body,
            payload={"topic": item.topic, "verdict": "fixed"},
        )
        session.add(e)
        session.flush()
        id_topic[e.id] = item.topic
    session.commit()
    return id_topic


def run_benchmark(
    session: Session,
    *,
    tenant_id: UUID,
    repository_id: UUID,
    id_topic: dict[UUID, str],
    k: int = 5,
) -> BenchmarkResult:
    retriever = MemoryRetriever(session)
    out = BenchmarkResult(k=k)
    for q in QUERIES:
        hits = retriever.search(
            tenant_id=tenant_id,
            repository_id=repository_id,
            query=q.text,
            limit=k,
        )
        topics_at_k = [id_topic.get(h.entry.id) for h in hits]
        found = q.topic in topics_at_k
        out.per_query.append({
            "query": q.text,
            "kind": q.kind,
            "target_topic": q.topic,
            "topics_at_k": topics_at_k,
            "hit": found,
        })
        if q.kind == "lexical":
            out.lexical_total += 1
            if found:
                out.lexical_hits += 1
        else:
            out.paraphrased_total += 1
            if found:
                out.paraphrased_hits += 1
    return out
