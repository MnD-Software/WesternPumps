"""Surveys, checklists, gate checks, approval ledger and audit protection."""
from alembic import op

from app.erp_schema import protect_audit_trail, upgrade_erp_schema

revision = "0007_erp_operations"
down_revision = "0006_enterprise_workspace"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    upgrade_erp_schema(conn)
    protect_audit_trail(conn)


def downgrade():
    raise RuntimeError("Export and review operational records before removing these tables")
