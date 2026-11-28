"""
PostgreSQL Row-Level Security (RLS) helpers and transaction-scoped tenant context.

How it works:
- Uses `SET LOCAL app.current_tenant = '<uuid>'` inside `transaction.atomic()`.
- `SET LOCAL` automatically resets when the transaction commits or rolls back,
  making it 100% safe with PgBouncer transaction pooling.
- On SQLite (dev smoke fallback only), tracks tenant via `contextvars` so ORM
  TenantManager filtering still isolates queries; real kernel RLS runs on PostgreSQL.
"""
from __future__ import annotations

import contextlib
import contextvars
import uuid
from typing import Iterator

import structlog
from django.db import connection, transaction
from django.db.migrations.operations.base import Operation

_current_tenant_id: contextvars.ContextVar[uuid.UUID | None] = contextvars.ContextVar(
    "beesync_current_tenant_id", default=None
)


def get_current_tenant_id() -> uuid.UUID | None:
    return _current_tenant_id.get()


def is_postgresql() -> bool:
    return connection.vendor == "postgresql"


def _set_pg_tenant(tenant_id: uuid.UUID | None) -> None:
    if not is_postgresql():
        return
    val = str(tenant_id) if tenant_id else ""
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.current_tenant', %s, true)", [val])


@contextlib.contextmanager
def tenant_context(tenant_id: uuid.UUID) -> Iterator[uuid.UUID]:
    """
    Activate tenant isolation for both PostgreSQL RLS (`SET LOCAL`) and ORM TenantManager.
    Always wraps execution in a transaction so `SET LOCAL` has strict transaction scope.
    """
    token = _current_tenant_id.set(tenant_id)
    structlog.contextvars.bind_contextvars(tenant_id=str(tenant_id))
    try:
        with transaction.atomic():
            _set_pg_tenant(tenant_id)
            yield tenant_id
    finally:
        _current_tenant_id.reset(token)
        structlog.contextvars.unbind_contextvars("tenant_id")


@contextlib.contextmanager
def clear_tenant_context() -> Iterator[None]:
    """Explicitly clear active tenant context (fail-closed: 0 rows visible under RLS)."""
    token = _current_tenant_id.set(None)
    try:
        with transaction.atomic():
            _set_pg_tenant(None)
            yield
    finally:
        _current_tenant_id.reset(token)


class EnableRLS(Operation):
    """
    Reusable Django migration operation to enable & force fail-closed PostgreSQL RLS
    on any tenant-owned table. Safe no-op on SQLite.
    """

    reversible = True

    def __init__(self, table_name: str, policy_name: str | None = None) -> None:
        self.table_name = table_name
        self.policy_name = policy_name or f"{table_name}_tenant_isolation"

    def state_forwards(self, app_label: str, state) -> None:
        pass

    def database_forwards(self, app_label: str, schema_editor, from_state, to_state) -> None:
        if schema_editor.connection.vendor != "postgresql":
            return
        qn = schema_editor.quote_name
        tbl = qn(self.table_name)
        pol = qn(self.policy_name)
        schema_editor.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        schema_editor.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        schema_editor.execute(f"DROP POLICY IF EXISTS {pol} ON {tbl};")
        schema_editor.execute(
            f"""
            CREATE POLICY {pol} ON {tbl}
                USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid);
            """
        )

    def database_backwards(self, app_label: str, schema_editor, from_state, to_state) -> None:
        if schema_editor.connection.vendor != "postgresql":
            return
        qn = schema_editor.quote_name
        tbl = qn(self.table_name)
        pol = qn(self.policy_name)
        schema_editor.execute(f"DROP POLICY IF EXISTS {pol} ON {tbl};")
        schema_editor.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        schema_editor.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    def describe(self) -> str:
        return f"Enable & force PostgreSQL RLS policy on {self.table_name}"
