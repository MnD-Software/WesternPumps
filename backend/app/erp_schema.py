"""Idempotent ERP schema upgrade shared by Alembic and by `ensure_schema`.

Some deployments start the API without running Alembic, so the same additive
steps have to be safe from either entry point and safe to repeat."""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import CreateColumn

from app.db import Base

logger = logging.getLogger(__name__)
# Departmental budgets and claims have no project.
NOW_NULLABLE = [("erp_cost_centres", "project_id"), ("erp_expenses", "project_id")]


def erp_tables():
    from app import hr_models, erp_advanced_models, erp_models, erp_operations_models  # noqa: F401 - register metadata
    return [table for table in Base.metadata.sorted_tables if table.name.startswith("erp_")]


def upgrade_erp_schema(conn: Connection) -> list[str]:
    """Create missing ERP tables, add missing columns, relax two NOT NULLs."""
    tables = erp_tables()
    Base.metadata.create_all(conn, tables=tables, checkfirst=True)
    changes = []
    dialect = conn.dialect.name
    quote = conn.dialect.identifier_preparer.quote
    for table in tables:
        existing = {column["name"] for column in inspect(conn).get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            # A foreign key is not added by ALTER here; SQLite cannot and the API validates references.
            definition = str(CreateColumn(column).compile(dialect=conn.dialect)).strip()
            if not column.nullable and column.server_default is None:
                definition = definition.replace(" NOT NULL", "")
            conn.execute(text(f"ALTER TABLE {quote(table.name)} ADD COLUMN {definition}"))
            changes.append(f"{table.name}.{column.name}")
    for table_name, column_name in NOW_NULLABLE:
        current = next(c for c in inspect(conn).get_columns(table_name) if c["name"] == column_name)
        if current["nullable"]:
            continue
        if dialect == "postgresql":
            conn.execute(text(f"ALTER TABLE {table_name} ALTER COLUMN {column_name} DROP NOT NULL"))
        elif dialect in {"mysql", "mariadb"}:
            conn.execute(text(f"ALTER TABLE {table_name} MODIFY COLUMN {column_name} INTEGER NULL"))
        else:
            from alembic.migration import MigrationContext
            from alembic.operations import Operations
            with Operations(MigrationContext.configure(conn)).batch_alter_table(table_name) as batch:
                batch.alter_column(column_name, existing_type=current["type"], nullable=True)
        changes.append(f"{table_name}.{column_name} nullable")
    return changes


TRIGGERS = {
    "sqlite": [
        "CREATE TRIGGER IF NOT EXISTS audit_logs_no_update BEFORE UPDATE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit trail is append-only'); END",
        "CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete BEFORE DELETE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit trail is append-only'); END",
    ],
    "postgresql": [
        "CREATE OR REPLACE FUNCTION audit_logs_append_only() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'audit trail is append-only'; END; $$ LANGUAGE plpgsql",
        "DROP TRIGGER IF EXISTS audit_logs_no_change ON audit_logs",
        "CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE PROCEDURE audit_logs_append_only()",
    ],
    "mysql": [
        "DROP TRIGGER IF EXISTS audit_logs_no_update",
        "CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit trail is append-only'",
        "DROP TRIGGER IF EXISTS audit_logs_no_delete",
        "CREATE TRIGGER audit_logs_no_delete BEFORE DELETE ON audit_logs FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit trail is append-only'",
    ],
}


def protect_audit_trail(conn: Connection) -> bool:
    """Block edits to audit rows inside the database itself.

    Managed databases may refuse trigger creation. The application still works
    then, and /api/erp/system-health reports that the protection is missing."""
    if not inspect(conn).has_table("audit_logs"):
        return False
    statements = TRIGGERS.get("mysql" if conn.dialect.name == "mariadb" else conn.dialect.name, [])
    if conn.dialect.name == "postgresql" and audit_trail_protected(conn):
        return True  # avoid taking a table lock on every start
    try:
        with conn.begin_nested():
            for statement in statements:
                conn.exec_driver_sql(statement)
        return bool(statements)
    except SQLAlchemyError:
        logger.warning("Could not install append-only audit triggers; database privileges may be missing", exc_info=True)
        return False


def audit_trail_protected(conn: Connection) -> bool:
    dialect = conn.dialect.name
    if dialect == "sqlite":
        sql = "SELECT count(*) FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'audit_logs_no_%'"
    elif dialect == "postgresql":
        sql = "SELECT count(*) FROM pg_trigger WHERE tgname = 'audit_logs_no_change' AND NOT tgisinternal"
    elif dialect in {"mysql", "mariadb"}:
        sql = "SELECT count(*) FROM information_schema.triggers WHERE trigger_schema = DATABASE() AND trigger_name LIKE 'audit_logs_no_%'"
    else:
        return False
    return bool(conn.execute(text(sql)).scalar())


def upgrade_inventory_quality(conn):
    """Add source-quality flags while preserving legacy balances as confirmed."""
    from app.models import Part
    if not inspect(conn).has_table("parts"):
        return []
    existing = {c["name"] for c in inspect(conn).get_columns("parts")}
    changes = []
    for name in ("stock_balance_confirmed", "reorder_level_confirmed", "inventory_source"):
        if name not in existing:
            definition = str(CreateColumn(Part.__table__.c[name]).compile(dialect=conn.dialect))
            conn.execute(text(f"ALTER TABLE parts ADD COLUMN {definition}"))
            changes.append(name)
    return changes
