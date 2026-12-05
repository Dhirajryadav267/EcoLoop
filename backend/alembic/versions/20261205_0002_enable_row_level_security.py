"""Enable Row Level Security on every table (Supabase hardening).

Supabase exposes the ``public`` schema through its Data API, and the
publishable key is public by design. EcoLoop never uses that API: all
access goes through the FastAPI backend, which connects as the table owner
and is therefore not subject to RLS. Enabling RLS with *no policies* makes
every table unreachable through the Data API while leaving the backend
unaffected.

Every later migration that creates a table must call ``enable_rls`` for it.
No-op on non-PostgreSQL databases (the SQLite test harness).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "alembic_version",
    "users",
    "user_roles",
    "profiles",
    "oauth_accounts",
    "refresh_tokens",
    "system_settings",
    "audit_logs",
)


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if not _is_postgres():
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    if not _is_postgres():
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
