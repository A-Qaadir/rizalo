"""Model registry — import every ORM module here so Base.metadata
is complete as soon as `app.models` is imported.

Without this, a route that only uses (say) TenantAICredential would
resolve its FK to `tenants.id` at request time and fail with
NoReferencedTableError because Tenant hadn't been imported into
the same Python process yet. The alembic migration created the
table in Postgres, but the ORM registry inside the running process
didn't know about it.

New ORM modules MUST be added here. The import order doesn't
matter — SQLAlchemy resolves relationships lazily — only that
every module is imported at least once before the first query.
"""

from app.models import (  # noqa: F401
    ai_byok,
    api_token,
    brain,
    identity,
    repair,
    repository,
    runtime,
    testing,
    testing_ext,
)
