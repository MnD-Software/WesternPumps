"""Add CRM/ERP tables without altering the inventory ledger."""
from alembic import op
from app.db import Base
from app import erp_models  # register ERP metadata

revision = "0005_crm_erp"
down_revision = "0004_request_not_issued"
branch_labels = None
depends_on = None


def upgrade():
    tables = [t for t in Base.metadata.sorted_tables if t.name.startswith("erp_")]
    Base.metadata.create_all(op.get_bind(), tables=tables, checkfirst=True)


def downgrade():
    raise RuntimeError("ERP data must be exported and reviewed before removing Phase 2 tables")
